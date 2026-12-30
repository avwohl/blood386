"""Compile the test bodies shipped in the pinned Blood release's language examples."""

import os
import re
import shutil
from pathlib import Path

import pytest
from uc386 import dos_emu

from blood386.cli import BLOOD_VERSION, assemble, frontend
from blood386.link import flat_image, link, write_exe

# Pin the case counts. A change to upstream test syntax must not silently
# remove coverage when we update the reference checkout.
EXAMPLES = {
    "byte_keys": 1,
    "bytes": 2,
    "cli/main": 2,
    "concurrency": 2,
    "defer": 2,
    "filter": 3,
    "hello": 1,
    "idioms": 6,
    "ints": 9,
    "io": 3,
    "kqueue_server": 2,
    "memfs": 2,
    "par_bytes_tests": 2,
    "smoke": 4,
    "top3": 3,
    "tour": 8,
}


def prepare(reference, folder, example):
    data = (reference / "skills/blood/examples" / (example + ".blood")).read_text(encoding="utf-8")
    namespace = re.search(r"^namespace (.+)$", data, re.MULTILINE)[1]
    deps = ""
    if example == "idioms":
        shutil.copytree(reference / "pkg/abi", folder / "pkg/abi")
        (folder / "workspace.blood").write_text('Workspace { members: [".", "pkg/abi"] }\n')
        deps = 'deps: [Dep { name: "abi" }]'
    (folder / "package.blood").write_text(
        f'Package {{\n name: "probe"\n version: "0.1.0"\n entry: "{namespace}.main"\n {deps}\n}}\n'
    )
    # Blood's test harness runs on the host. Give each test body its own
    # scope in one DOS entry point. Preserve calls to the example's main.
    data = re.sub(r"\bmain\(", "sample_main(", data)
    cases = re.findall(r'^test "[^"\n]+" \{\n(.*?)^\}', data, re.MULTILINE | re.DOTALL)
    assert len(cases) == EXAMPLES[example]
    failures = "std.sys.IoError, std.Malformed, std.Overflow, std.NotFound, std.DivByZero"
    failures += {"tour": ", TooBig", "cli/main": ", cli.Usage"}.get(example, "")
    data += "\npub fn main() needs { std.sys.Stdio } fails { " + failures + " } {\n"
    for body in cases:
        data += "    if true {\n" + body + "    }\n"
    data += f'    std.sys.Stdio.write_out("ok {len(cases)}\\r\\n")?\n}}\n'
    (folder / "main.blood").write_text(data, encoding="utf-8")


@pytest.mark.parametrize("example", EXAMPLES)
def test_upstream(example, tmp_path, dosbox):
    source = os.environ.get("BLOOD_SOURCE")
    if not source:
        pytest.skip(f"set BLOOD_SOURCE to a Blood v{BLOOD_VERSION} source checkout")
    package = tmp_path / "pkg"
    package.mkdir()
    prepare(Path(source), package, example)
    app = frontend(package, None, tmp_path)
    image = link([assemble(tmp_path, False), app], 2 << 20)
    write_exe(image, tmp_path / "PROBE.EXE", 256 << 10)
    (tmp_path / "RUN.BAT").write_bytes(
        b"@echo off\r\nset DOS32A=/NOWARN:9004\r\nPROBE.EXE > OUT.TXT\r\n"
        b"if errorlevel 1 goto failed\r\necho success > PASS.TXT\r\n:failed\r\nexit\r\n"
    )
    files = dosbox(tmp_path)
    assert "PASS.TXT" in files
    expected = f"ok {EXAMPLES[example]}"
    assert files["OUT.TXT"].read_bytes() == (expected + "\r\n").encode()
    # CLI has over 1 MiB of code. Only the LE loader can fit it.
    if example != "cli/main":
        raw = flat_image(link([assemble(tmp_path, True), app], 2 << 20))
        result = dos_emu.run(raw, argv=["probe"], fs_mode="strict83")
        assert not result.error and not result.timed_out, result
        assert result.exit_code == 0 and result.stdout == expected + "\n", result
