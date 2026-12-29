"""Compile real packages once. Exercise both DOS entry conventions."""

import os
import struct
import subprocess
import zipfile
from pathlib import Path

import pytest
from iced_x86 import CpuidFeature, Decoder, Mnemonic
from uc386 import dos_emu

from blood386.cli import assemble, frontend, main
from blood386.link import flat_image, link, write_exe

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ["hello", "args", "wc", "tasks", "files", "divide", "clock"]
PROGRAMS = [*EXAMPLES, "trap", "streams"]
BINARY = bytes(range(256)) * 513


@pytest.fixture(scope="session")
def programs(tmp_path_factory):
    folder = tmp_path_factory.mktemp("dos")
    runtime = assemble(folder, False)
    flat = assemble(folder, True)
    images = {}
    for name in PROGRAMS:
        package = ROOT / ("examples" if name in EXAMPLES else "tests") / name
        app = frontend(package, None, tmp_path_factory.mktemp(name))
        exe = link([runtime, app], 2 << 20)
        write_exe(exe, folder / f"{name}.exe", 256 << 10)
        images[name] = (exe, flat_image(link([flat, app], 2 << 20)))
    return folder, images


def emulate(programs, name, *args, data=b"", status=0):
    _, images = programs
    result = dos_emu.run(images[name][1], argv=[name, *args], stdin_bytes=data, fs_mode="strict83")
    assert not result.error and not result.timed_out, result
    assert result.exit_code == status, result
    return result


@pytest.mark.parametrize("name", PROGRAMS)
def test_386_instructions_and_header(programs, name):
    folder, images = programs
    exe = (folder / f"{name}.exe").read_bytes()
    assert exe[:2] == b"MZ"
    (le,) = struct.unpack_from("<I", exe, 0x3C)
    assert exe[le : le + 2] == b"LE"
    assert struct.unpack_from("<I", exe, le + 0xAC)[0] == 256 << 10
    allowed = {
        CpuidFeature.INTEL8086,
        CpuidFeature.INTEL186,
        CpuidFeature.INTEL286,
        CpuidFeature.INTEL386,
    }
    for insn in Decoder(32, images[name][0].text):
        assert not insn.is_invalid
        # LLVM emits REP BSF for nonzero inputs. Newer decoders call
        # that byte sequence TZCNT. A 386 ignores REP and executes BSF.
        if insn.mnemonic == Mnemonic.TZCNT:
            continue
        assert set(insn.cpuid_features()) <= allowed, (name, insn.ip, str(insn))


def test_hello_and_arguments(programs):
    assert emulate(programs, "hello").stdout == "Hello from Blood on a 386!\n"
    assert emulate(programs, "args").stdout == ""
    assert emulate(programs, "args", "abc", "two words", "").stdout == "[abc]\n[two words]\n[]\n"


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


def test_growth_and_short_reads(programs):
    for data in (b"", b"\x00\xff", b"abc\n", b"hello\r\n" * 12000):
        lines = data.count(b"\n")
        expected = f"{lines} lines, {len(data)} bytes\n"
        assert emulate(programs, "wc", data=data).stdout == expected


def test_inline_task_io(programs):
    assert emulate(programs, "tasks").stdout == "task 3\ntask 4\nwidth=1 sum=25\n"


@pytest.mark.parametrize("size", [0, 1, 4095, 4096, 32767, 32768, 65535, 65536, len(BINARY)])
def test_binary_task_io(programs, size):
    data = BINARY[:size]
    result = emulate(programs, "streams", data=data)
    assert result.stdout.encode("latin1") == data
    assert result.vfiles[b"C:\\COPY.BIN"] == data


def test_clock(programs):
    assert emulate(programs, "clock").stdout == "DOS clock ticked\n"


def test_file_roundtrip(programs):
    result = emulate(programs, "files")
    assert result.stdout == "Blood file I/O\n"
    assert result.vfiles[b"C:\\DEMO.TXT"] == b"Blood file I/O\r\n"


def test_division_and_errors(programs):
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
        result = emulate(programs, "divide", str(x), str(y))
        assert result.stdout == f"{q} remainder {x - q * y}\n"
    assert emulate(programs, "divide", "2", "0", status=2).stderr == "invalid divisor\n"
    assert "assertion_failed" in emulate(programs, "trap", status=101).stderr
    assert not emulate(programs, "trap", "ok").stderr


def dos_batch(folder, finish, suite):
    # A bare FreeDOS boot has no mouse driver. Keep DOS/32A warning 9004
    # out of redirected stdout without masking other extender warnings.
    batch = ["@echo off", "set DOS32A=/NOWARN:9004"]
    if suite == "install":
        # A: holds the boot files and ZIP. B: is a fresh installation target.
        batch.extend(
            [
                r"set DOSDIR=A:\FREEDOS",
                r"set TEMP=A:\FREEDOS",
                r"mkdir A:\FREEDOS",
                r"mkdir A:\FREEDOS\BIN",
                r"echo dir devel B:\DEVEL>A:\FREEDOS\BIN\FDNPKG.CFG",
                "FDINST INSTALL BLOOD386.ZIP > INST.LOG",
                "if errorlevel 1 goto failed",
                r"if not exist B:\DEVEL\BLOOD386\HELLO.EXE goto failed",
                r"set PATH=B:\DEVEL\BLOOD386;A:\.",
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
def test_dosbox(programs, dosbox, suite, tmp_path):
    """Boot the actual MZ/LE files with DOS/32A and DOS redirection."""
    for name in PROGRAMS:
        (tmp_path / f"{name}.exe").write_bytes((programs[0] / f"{name}.exe").read_bytes())
    expected = dos_batch(tmp_path, "exit", suite)
    files = dosbox(tmp_path)
    for name, data in expected.items():
        assert files[name].read_bytes() == data
    assert "PASS.TXT" in files, "DOS program returned an unexpected errorlevel"


@pytest.mark.parametrize("suite", ["examples", "streams", "install"])
def test_freedos(programs, tmp_path, suite):
    """Boot FreeDOS from a disposable FAT12 floppy, then inspect the disk."""
    archive = os.environ.get("FREEDOS_ZIP")
    if not archive:
        pytest.skip("set FREEDOS_ZIP to the FreeDOS 1.4 Floppy Edition archive")
    source = tmp_path / "original.img"
    disk = tmp_path / "test.img"
    with zipfile.ZipFile(archive) as z:
        original = z.read("144m/x86BOOT.img")
    source.write_bytes(original)
    # Keep the FreeDOS boot sector and its exact 1.44 MB geometry.
    blank = bytearray(len(original))
    blank[:512] = original[:512]
    for sector in (1, 10):
        blank[sector * 512 : sector * 512 + 3] = b"\xf0\xff\xff"
    disk.write_bytes(blank)
    subprocess.run(
        ["mcopy", "-i", source, "::KERNEL.SYS", "::FREEDOS/BIN/COMMAND.COM", tmp_path],
        check=True,
    )
    expected = dos_batch(tmp_path, "DONE.COM", suite)
    (tmp_path / "FDCONFIG.SYS").write_bytes(
        b"FILES=40\r\nSHELL=A:\\COMMAND.COM A:\\ /E:2048 /P=A:\\RUN.BAT\r\n"
    )
    # Signal completion through QEMU's isa-debug-exit port.
    (tmp_path / "DONE.COM").write_bytes(b"\xba\xf4\x00\xb0\x2a\xee\xf4")
    files = ["KERNEL.SYS", "COMMAND.COM", "FDCONFIG.SYS", "RUN.BAT", "DONE.COM", "IN.TXT"]
    names = ["streams"] if suite == "streams" else [*EXAMPLES, "trap"]
    drives = []
    if suite == "install":
        if not os.environ.get("FDNPKG_ZIP") or not os.environ.get("BLOOD386_RELEASE"):
            pytest.skip("set FDNPKG_ZIP and BLOOD386_RELEASE to test the package on FreeDOS")
        with zipfile.ZipFile(os.environ["FDNPKG_ZIP"]) as tools:
            (tmp_path / "FDINST.EXE").write_bytes(tools.read("BIN/FDINST.EXE"))
        files.extend(
            ["FDINST.EXE", Path(os.environ["BLOOD386_RELEASE"]).resolve() / "BLOOD386.ZIP"]
        )
        names = ["trap"]  # All seven examples must come from the installed package.
        (tmp_path / "target.img").write_bytes(blank)
        drives = ["-drive", "file=target.img,format=raw,if=floppy,index=1"]
    executables = [programs[0] / f"{name}.exe" for name in names]
    subprocess.run(["mcopy", "-i", disk, *files, *executables, "::"], cwd=tmp_path, check=True)
    result = subprocess.run(
        [
            "qemu-system-i386",
            "-cpu",
            "486",
            "-m",
            "16",
            "-drive",
            "file=test.img,format=raw,if=floppy",
            *drives,
            "-boot",
            "a",
            "-nic",
            "none",
            "-display",
            "none",
            "-serial",
            "none",
            "-monitor",
            "none",
            "-no-reboot",
            "-device",
            "isa-debug-exit,iobase=0xf4,iosize=0x04",
        ],
        cwd=tmp_path,
        check=False,
        timeout=90,
    )
    assert result.returncode == 2 * 42 + 1
    subprocess.run(["mdir", "-i", disk, "::"], check=True)
    if suite == "install":
        subprocess.run(["mcopy", "-i", disk, "::INST.LOG", "-"], check=True)
    for name, data in expected.items():
        assert subprocess.check_output(["mcopy", "-i", disk, "::" + name, "-"]) == data
    subprocess.run(["mcopy", "-i", disk, "::PASS.TXT", "-"], check=True)
