"""The guest gets BLOOD.EXE and text, never a prebuilt example or host compiler."""

import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    "hello": ("", b"Hello from Blood on a 386!\r\n"),
    "args": (' hi "two words"', b"[hi]\r\n[two words]\r\n"),
    "divide": (" -90000000003 7", b"-12857142857 remainder -4\r\n"),
    "wc": (" < DATA.TXT", b"12000 lines, 84000 bytes\r\n"),
    "files": ("", b"Blood file I/O\r\n"),
    "tasks": ("", b"task 3\r\ntask 4\r\nwidth=1 sum=25\r\n"),
    "clock": ("", b"DOS clock ticked\r\n"),
}

CUSTOM = r"""namespace maths

pub fn main() needs { std.sys.Stdio, std.sys.Env } fails { std.sys.IoError } {
    let words = std.os.args()
    let n = std.num.parse_u64(words[0]) ?? 0
    let sum: u64 = 0
    for i in 0..n { sum += fib(i) }
    assert (false && div(1, 0) == 1) == false
    assert true || div(1, 0) == 2
    assert (1u64 << 63) == 9223372036854775808u64
    assert -9223372036854775808i64 < 0
    assert 2i64 + 3 * 4 == 14
    assert "ok" == "ok"
    assert mix(2, 3, 4) == 14
    let hits: u64 = 0
    for i in 0..20u64 {
        if i < 2 { continue }
        if i == 3 { continue }
        if i == 7 { break }
        loop { hits += 1; break }
    }
    assert hits == 4
    assert (255u8).to_u64() == 255
    assert 18446744073709551615u64 / 3 == 6148914691236517205u64
    std.sys.Stdio.write_out("${label("sum")}=$sum\r\n")?
}

priv fn fib(n: u64) -> u64 {
    if n < 2 { n } else { fib(n - 1) + fib(n - 2) }
}
priv fn label(s: str) -> str { "[$s]" }
priv fn div(a: i64, b: i64) -> i64 { a / b }
priv fn mix(a: i64, b: i64, c: i64) -> i64 { a + b * c }
"""


@pytest.fixture(scope="session")
def compiler(tmp_path_factory):
    pytest.importorskip("ziglang")
    output = tmp_path_factory.mktemp("compiler") / "BLOOD.EXE"
    subprocess.run(
        [sys.executable, ROOT / "tools/build_compiler.py", "-o", output], check=True, cwd=ROOT
    )
    return output


def disk(folder, compiler, finish):
    shutil.copy(compiler, folder)
    subprocess.run(
        [
            "nasm",
            "-f",
            "bin",
            "-DPROGRAM='BLOOD.EXE'",
            ROOT / "tests/capture.asm",
            "-o",
            folder / "CHECK.COM",
        ],
        check=True,
    )
    (folder / "DATA.TXT").write_bytes(b"hello\r\n" * 12000)
    (folder / "MATHS.BLD").write_bytes(CUSTOM.replace("\n", "\r\n").encode())
    (folder / "BAD.BLD").write_bytes(b"namespace bad\r\npub fn main() { let n: u8 = 256 }\r\n")
    commands = ["@echo off", "set DOS32A=/NOWARN:9004"]
    expected = {}
    for name, (args, answer) in CASES.items():
        stem = name.upper()
        source = (ROOT / "examples" / name / "main.blood").read_text(encoding="utf-8")
        (folder / (stem + ".BLD")).write_bytes(source.replace("\n", "\r\n").encode())
        # Reuse the same output to fit the complete suite on a boot floppy.
        commands += [
            f"BLOOD {stem}.BLD -o APP.EXE",
            "if errorlevel 1 goto fail",
            f"APP{args} > {stem}.OUT",
            "if errorlevel 1 goto fail",
        ]
        expected[stem + ".OUT"] = answer
    commands += [
        "BLOOD MATHS.BLD",
        "if errorlevel 1 goto fail",
        "CHECK BAD.BLD -o MATHS.EXE",
        "if errorlevel 2 goto fail",
        "if not errorlevel 1 goto fail",
        "MATHS 10 > MATHS.OUT",
        "if errorlevel 1 goto fail",
        "MATHS 5 > AGAIN.OUT",
        "if errorlevel 1 goto fail",
        # Create a new program at the guest prompt and compile it in place.
        "echo namespace fresh>NEW.BLD",
        "echo pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {>>NEW.BLD",
        r'echo std.sys.Stdio.write_out("Built here\r\n")? }>>NEW.BLD',
        "BLOOD NEW.BLD",
        "if errorlevel 1 goto fail",
        "NEW > NEW.OUT",
        "if errorlevel 1 goto fail",
        "echo success > PASS.TXT",
        ":fail",
        finish,
    ]
    expected.update(
        {
            "ERR.TXT": b"BAD.BLD(2): integer literal out of range\r\n",
            "MATHS.OUT": b"[sum]=88\r\n",
            "AGAIN.OUT": b"[sum]=7\r\n",
            "NEW.OUT": b"Built here\r\n",
        }
    )
    (folder / "RUN.BAT").write_bytes(("\r\n".join(commands) + "\r\n").encode("ascii"))
    return expected


def test_freedos_compiler(compiler, tmp_path, freedos):
    expected = disk(tmp_path, compiler, "DONE.COM")
    inputs = [p.name for p in tmp_path.iterdir() if p.name != "RUN.BAT"]
    freedos(inputs, expected)


def test_readme_program_on_freedos(compiler, tmp_path, freedos):
    """Use the source and DOS commands that appear in the user's first build."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    guide = readme.split("## Compile your own program\n", 1)[1].split("\n## ", 1)[0]
    editor, source, commands = re.findall(r"```\w+\n(.*?)\n```", guide, re.DOTALL)
    assert editor == "EDIT DEMO.BLD"
    assert commands.splitlines() == ["BLOOD DEMO.BLD", "DEMO.EXE"]
    (tmp_path / "DEMO.BLD").write_bytes((source + "\n").replace("\n", "\r\n").encode("ascii"))
    build, run = commands.splitlines()
    batch = [
        "@echo off",
        "set DOS32A=/NOWARN:9004",
        build,
        "if errorlevel 1 goto fail",
        f"{run} > OUT.TXT",
        "if errorlevel 1 goto fail",
        "echo success > PASS.TXT",
        ":fail",
        "DONE.COM",
    ]
    (tmp_path / "RUN.BAT").write_bytes(("\r\n".join(batch) + "\r\n").encode("ascii"))
    freedos([compiler, "DEMO.BLD"], {"OUT.TXT": b"Hello from FreeDOS!\r\n"})


def test_upstream_hello_on_freedos(compiler, tmp_path, freedos):
    """Compile upstream source as shipped, using only the native DOS compiler."""
    reference = os.environ.get("BLOOD_SOURCE")
    if not reference:
        pytest.skip("set BLOOD_SOURCE to the pinned Blood source checkout")
    source = Path(reference) / "skills/blood/examples/hello.blood"
    shutil.copyfile(source, tmp_path / "HELLO.BLD")
    (tmp_path / "RUN.BAT").write_bytes(
        b"@echo off\r\nset DOS32A=/NOWARN:9004\r\n"
        b"BLOOD HELLO.BLD\r\nif errorlevel 1 goto fail\r\n"
        b"HELLO > OUT.TXT\r\nif errorlevel 1 goto fail\r\n"
        b"echo success > PASS.TXT\r\n:fail\r\nDONE.COM\r\n"
    )
    freedos([compiler, "HELLO.BLD"], {"OUT.TXT": b"hello, world\n"})


def test_dosbox_compiler(compiler, tmp_path, dosbox):
    expected = disk(tmp_path, compiler, "exit")
    files = dosbox(tmp_path)
    for name, data in expected.items():
        assert files[name].read_bytes() == data
    assert "PASS.TXT" in files
    exe = files["MATHS.EXE"].read_bytes()
    le = struct.unpack_from("<I", exe, 0x3C)[0]
    assert exe[:2] == b"MZ" and exe[le : le + 2] == b"LE"
    names = le + struct.unpack_from("<I", exe, le + 88)[0]
    assert exe[names : names + 6] == b"\x05MATHS"
    assert len(exe) < 65536


def test_sizes_and_errors(compiler, tmp_path, dosbox):
    shutil.copy(compiler, tmp_path)
    commands = ["@echo off", "set DOS32A=/NOWARN:9004"]
    # Exercise the larger LE layouts and calls across code page boundaries.
    for n in (100, 400, 1300):
        body = "let a: u64 = 0\n" + "a += 1\n" * n + f"assert a == {n}\n"
        source = "namespace size\npub fn main() -> u8 {\n" + body + "17\n}\n"
        (tmp_path / f"N{n}.BLD").write_text(source, encoding="ascii")
        commands += [
            f"BLOOD N{n}.BLD",
            "if errorlevel 1 goto fail",
            f"N{n}",
            "if errorlevel 18 goto fail",
            "if not errorlevel 17 goto fail",
        ]

    bad = [
        "let a: bool = 12",
        "let a = unknown",
        'let x = "unterminated',
        "let a = 1 +",
        'std.sys.Stdio.write_out("oops")?',
        "let a = " + "(" * 120 + "1" + ")" * 120,
        "let a = 1\n" + "a += 1\n" * 3000,
        " " * 65536,
    ]
    for i, body in enumerate(bad):
        source = "namespace bad\npub fn main() {\n" + body + "\n}\n"
        (tmp_path / f"E{i}.BLD").write_text(source, encoding="ascii")
        commands += [
            f"BLOOD E{i}.BLD",
            "if errorlevel 2 goto fail",
            "if not errorlevel 1 goto fail",
            f"if exist E{i}.EXE goto fail",
        ]
    commands += ["echo success > PASS.TXT", ":fail", "exit"]
    (tmp_path / "RUN.BAT").write_bytes(("\r\n".join(commands) + "\r\n").encode())
    files = dosbox(tmp_path)
    assert "PASS.TXT" in files
    sizes = [files[f"N{n}.EXE"].stat().st_size for n in (100, 400, 1300)]
    assert sizes[0] < sizes[1] < sizes[2]
