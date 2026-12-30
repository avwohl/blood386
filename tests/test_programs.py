"""Compile real packages once. Exercise both DOS entry conventions."""

import os
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from iced_x86 import CpuidFeature, Decoder, Mnemonic
from uc386 import dos_emu

from blood386.cli import main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ["hello", "args", "wc", "tasks", "files", "divide", "clock"]
PROGRAMS = [*EXAMPLES, "trap", "streams"]
BINARY = bytes(range(256)) * 513


def emulate(application, name, *args, data=b"", status=0):
    result = dos_emu.run(
        application(name).raw, argv=[name, *args], stdin_bytes=data, fs_mode="strict83"
    )
    assert not result.error and not result.timed_out, result
    assert result.exit_code == status, result
    return result


@pytest.mark.parametrize("name", [*PROGRAMS, "console", "sudoku", "transfer"])
def test_386_instructions_and_header(application, name):
    exe = application(name).exe.read_bytes()
    assert exe[:2] == b"MZ"
    (le,) = struct.unpack_from("<I", exe, 0x3C)
    assert exe[le : le + 2] == b"LE"
    assert struct.unpack_from("<I", exe, le + 0xAC)[0] == 256 << 10
    check_instructions(name, application(name).text)


def test_network_instructions(network_exe):
    # The first LE object is text. Inspect the assembled Blood, C and NASM together.
    exe = network_exe.read_bytes()

    def read32(offset):
        return struct.unpack_from("<I", exe, offset)[0]

    le = read32(0x3C)
    assert exe[le : le + 2] == b"LE"
    size = read32(le + read32(le + 0x40))
    start = read32(le + 0x80)
    assert 0 < size <= len(exe) - start
    check_instructions("NETTEST", exe[start : start + size])


def check_instructions(name, text):
    allowed = {
        CpuidFeature.INTEL8086,
        CpuidFeature.INTEL186,
        CpuidFeature.INTEL286,
        CpuidFeature.INTEL386,
    }
    for insn in Decoder(32, text):
        assert not insn.is_invalid
        # LLVM emits REP BSF for nonzero inputs. Newer decoders call
        # that byte sequence TZCNT. A 386 ignores REP and executes BSF.
        if insn.mnemonic == Mnemonic.TZCNT:
            continue
        assert set(insn.cpuid_features()) <= allowed, (name, insn.ip, str(insn))


def test_hello_and_arguments(application):
    assert emulate(application, "hello").stdout == "Hello from Blood on a 386!\n"
    assert emulate(application, "args").stdout == ""
    assert emulate(application, "args", "abc", "two words", "").stdout == "[abc]\n[two words]\n[]\n"


def test_c_object(tmp_path, dosbox):
    """The same C function must accept slices in both DOS entry conventions."""
    pytest.importorskip("ziglang")
    package = ROOT / "tests/ffi"
    obj, exe, flat = (tmp_path / f"PROBE.{suffix}" for suffix in ("O", "EXE", "BIN"))
    subprocess.run(
        [
            sys.executable,
            "-m",
            "ziglang",
            "cc",
            "-target",
            "x86-freestanding",
            "-mcpu=i386",
            "-Os",
            "-fno-stack-protector",
            "-c",
            package / "reverse.c",
            "-o",
            obj,
        ],
        check=True,
    )
    assert (
        main(["build", str(package), "--object", str(obj), "-o", str(exe), "--flat", str(flat)])
        == 0
    )
    result = dos_emu.run(flat.read_bytes())
    assert result.exit_code == 0 and result.stdout == "Dos386"
    (tmp_path / "RUN.BAT").write_bytes(b"@echo off\r\nPROBE > OUT.TXT\r\nexit\r\n")
    assert dosbox(tmp_path)["OUT.TXT"].read_bytes() == b"Dos386"


def test_cli_outputs(tmp_path):
    exe = tmp_path / "greet.exe"
    listing = tmp_path / "greet.s"
    flat = tmp_path / "greet.bin"
    assert (
        main(
            [
                "build",
                str(ROOT / "examples/hello"),
                "--entry",
                "hello.main",
                "-o",
                str(exe),
                "--stack-kib",
                "128",
                "--asm",
                str(listing),
                "--flat",
                str(flat),
            ]
        )
        == 0
    )
    data = exe.read_bytes()
    le = struct.unpack_from("<I", data, 0x3C)[0]
    names = le + struct.unpack_from("<I", data, le + 88)[0]
    assert data[names : names + 6] == b"\x05GREET"
    assert struct.unpack_from("<I", data, le + 0xAC)[0] == 128 << 10
    assert "main:" in listing.read_text(encoding="utf-8")
    assert dos_emu.run(flat).stdout == "Hello from Blood on a 386!\n"


def test_failed_build_keeps_existing_output(tmp_path, capfd):
    source = tmp_path / "broken package"
    source.mkdir()
    (source / "package.blood").write_bytes((ROOT / "examples/hello/package.blood").read_bytes())
    (source / "main.blood").write_text("namespace hello\npub fn main() { missing_function() }\n")
    output = tmp_path / "hello.exe"
    output.write_bytes(b"previous build")
    assert main(["build", str(source), "-o", str(output)]) == 1
    assert output.read_bytes() == b"previous build"
    assert "missing_function" in capfd.readouterr().err


def test_cli_heap_exhaustion(tmp_path, capfd):
    payload = tmp_path / "large input.bin"
    payload.write_bytes(BINARY)
    assert (
        main(["run", str(ROOT / "examples/wc"), "--heap-kib", "64", "--stdin", str(payload)]) == 101
    )
    captured = capfd.readouterr()
    assert "arena_out_of_memory" in captured.err
    assert not captured.out


def test_growth_and_short_reads(application):
    for data in (b"", b"\x00\xff", b"abc\n", b"hello\r\n" * 12000):
        lines = data.count(b"\n")
        expected = f"{lines} lines, {len(data)} bytes\n"
        assert emulate(application, "wc", data=data).stdout == expected


def test_inline_task_io(application):
    assert emulate(application, "tasks").stdout == "task 3\ntask 4\nwidth=1 sum=25\n"


@pytest.mark.parametrize("size", [0, 1, 4095, 4096, 32767, 32768, 65535, 65536, len(BINARY)])
def test_binary_task_io(application, size):
    data = BINARY[:size]
    result = emulate(application, "streams", data=data)
    assert result.stdout.encode("latin1") == data
    assert result.vfiles[b"C:\\COPY.BIN"] == data


def test_clock(application):
    assert emulate(application, "clock").stdout == "DOS clock ticked\n"


def test_file_roundtrip(application):
    result = emulate(application, "files")
    assert result.stdout == "Blood file I/O\n"
    assert result.vfiles[b"C:\\DEMO.TXT"] == b"Blood file I/O\r\n"


def test_division_and_errors(application):
    for x, y in [
        (-90_000_000_003, 7),
        (23, -5),
        (-23, -5),
        (2**63 - 1, 2**32 + 3),
        (-(2**62), 2**34 - 1),
        (0, 5),
    ]:
        q = abs(x) // abs(y)
        if (x < 0) != (y < 0):
            q = -q
        result = emulate(application, "divide", str(x), str(y))
        assert result.stdout == f"{q} remainder {x - q * y}\n"
    assert emulate(application, "divide", "2", "0", status=2).stderr == "invalid divisor\n"
    assert "assertion_failed" in emulate(application, "trap", status=101).stderr
    assert not emulate(application, "trap", "ok").stderr


def dos_batch(folder, finish, suite):
    # A bare FreeDOS boot has no mouse driver. Keep DOS/32A warning 9004
    # out of redirected stdout without masking other extender warnings.
    batch = ["@echo off", "set DOS32A=/NOWARN:9004"]
    if suite == "install":
        # A: holds the boot files. C: holds the package and installed programs.
        batch.extend(
            [
                r"set DOSDIR=A:\FREEDOS",
                r"set TEMP=A:\FREEDOS",
                r"mkdir A:\FREEDOS",
                r"mkdir A:\FREEDOS\BIN",
                r"echo dir devel C:\DEVEL>A:\FREEDOS\BIN\FDNPKG.CFG",
                r"FDINST INSTALL C:\BLOOD386.ZIP > INST.LOG",
                "if errorlevel 1 goto failed",
                r"if not exist C:\DEVEL\BLOOD386\TESTS\NETTEST.EXE goto failed",
                r"set PATH=C:\DEVEL\BLOOD386;C:\DEVEL\BLOOD386\TESTS;A:\.",
                r"C:",
                r"blood \DEVEL\BLOOD386\EXAMPLES\HELLO.BLD -o DEMO.EXE",
                "if errorlevel 1 goto failed",
                r"demo > A:\DEMO.OUT",
                "if errorlevel 1 goto failed",
                r"cd \DEVEL\BLOOD386\TESTS",
                r"console rogue < ROGUE.IN > A:\ROGUE.OUT",
                "if errorlevel 1 goto failed",
                r"console sokoban < SOKOBAN.IN > A:\SOKO.OUT",
                "if errorlevel 1 goto failed",
                r"console advent < ADVENT.IN > A:\SAVE.OUT",
                "if errorlevel 1 goto failed",
                r"console advent < RESTORE.IN > A:\LOAD.OUT",
                "if errorlevel 1 goto failed",
                r"sudoku solve < SUDOKU.IN > A:\GRID.OUT",
                "if errorlevel 1 goto failed",
                r"probe > A:\PROBE.OUT",
                "if errorlevel 1 goto failed",
                "A:",
            ]
        )
    if suite == "streams":
        (folder / "IN.TXT").write_bytes(BINARY)
        batch.extend(
            [
                "streams.exe < IN.TXT > OUT.BIN",
                "if errorlevel 1 goto failed",
                "echo success > PASS.TXT",
                ":failed",
                finish,
            ]
        )
        (folder / "RUN.BAT").write_bytes(("\r\n".join(batch) + "\r\n").encode("ascii"))
        return {"COPY.BIN": BINARY, "OUT.BIN": BINARY}
    cases = {
        "hello": ("", b"Hello from Blood on a 386!\r\n"),
        "args": (' hi "two words" 386', b"[hi]\r\n[two words]\r\n[386]\r\n"),
        "wc": (" < IN.TXT", b"12000 lines, 84000 bytes\r\n"),
        "tasks": ("", b"task 3\r\ntask 4\r\nwidth=1 sum=25\r\n"),
        "files": ("", b"Blood file I/O\r\n"),
        "clock": ("", b"DOS clock ticked\r\n"),
        "divide": (" -90000000003 7", b"-12857142857 remainder -4\r\n"),
    }
    for name, (params, _) in cases.items():
        batch.extend([f"{name}.exe{params} > {name}.out", "if errorlevel 1 goto failed"])
    batch.extend(
        [
            "divide.exe 42 0",
            "if errorlevel 3 goto failed",
            "if not errorlevel 2 goto failed",
            "trap.exe",
            "if errorlevel 102 goto failed",
            "if not errorlevel 101 goto failed",
            "echo success > PASS.TXT",
            ":failed",
            finish,
        ]
    )
    (folder / "RUN.BAT").write_bytes(("\r\n".join(batch) + "\r\n").encode("ascii"))
    (folder / "IN.TXT").write_bytes(b"hello\r\n" * 12000)
    return {name.upper() + ".OUT": expected for name, (_, expected) in cases.items()} | {
        "DEMO.TXT": b"Blood file I/O\r\n"
    }


@pytest.mark.parametrize("suite", ["examples", "streams"])
def test_dosbox(application, dosbox, suite, tmp_path):
    """Boot the actual MZ/LE files with DOS/32A and DOS redirection."""
    for name in PROGRAMS:
        (tmp_path / f"{name}.exe").write_bytes(application(name).exe.read_bytes())
    expected = dos_batch(tmp_path, "exit", suite)
    files = dosbox(tmp_path)
    for name, data in expected.items():
        assert files[name].read_bytes() == data
    assert "PASS.TXT" in files, "DOS program returned an unexpected errorlevel"


@pytest.mark.parametrize("suite", ["examples", "streams", "install"])
def test_freedos(application, tmp_path, suite, freedos):
    expected = dos_batch(tmp_path, "DONE.COM", suite)
    files = ["IN.TXT"]
    package = None
    names = ["streams"] if suite == "streams" else [*EXAMPLES, "trap"]
    if suite == "install":
        if not os.environ.get("FDNPKG_ZIP") or not os.environ.get("BLOOD386_RELEASE"):
            pytest.skip("set FDNPKG_ZIP and BLOOD386_RELEASE to test the package on FreeDOS")
        with zipfile.ZipFile(os.environ["FDNPKG_ZIP"]) as tools:
            (tmp_path / "FDINST.EXE").write_bytes(tools.read("BIN/FDINST.EXE"))
        from test_applications import DELIVERY, ESCAPE, RESTORED, SAVED, SOLUTION, dos_text

        files.append("FDINST.EXE")
        package = Path(os.environ["BLOOD386_RELEASE"]).resolve() / "BLOOD386.ZIP"
        names = []  # Every Blood executable must come from FDINST.
        expected.update(
            {
                "DEMO.OUT": b"Hello from Blood on a 386!\r\n",
                "ROGUE.OUT": dos_text(ESCAPE),
                "SOKO.OUT": dos_text(DELIVERY),
                "SAVE.OUT": dos_text(SAVED),
                "LOAD.OUT": dos_text(RESTORED),
                "GRID.OUT": dos_text(SOLUTION + "\n"),
                "PROBE.OUT": b"Dos386",
            }
        )
    files.extend(application(name).exe for name in names)
    freedos(files, expected, package=package)
