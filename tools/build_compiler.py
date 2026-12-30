"""Bootstrap the standalone FreeDOS compiler and its embedded DOS/32A runtime."""

import argparse
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import ziglang

from blood386.cli import assemble
from blood386.link import TEXT, link, write_exe

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "compiler"
ZIG = Path(ziglang.__file__).parent / ("zig.exe" if sys.platform == "win32" else "zig")
CAPACITY = 128 * 1024


def compile_c(work: Path, name: str) -> bytes:
    output = work / (name + ".o")
    subprocess.run(
        [
            ZIG,
            "cc",
            "-target",
            "x86-freestanding",
            "-mcpu=i386",
            "-Os",
            "-ffreestanding",
            "-fno-stack-protector",
            "-fno-pic",
            "-fno-pie",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            work,
            "-c",
            SOURCE / (name + ".c"),
            "-o",
            output,
        ],
        check=True,
    )
    return output.read_bytes()


def template(work: Path, startup: bytes) -> None:
    # All generated references are relative to the text object. Its final
    # symbol is the entry point for code emitted on DOS. Nothing in that
    # portion of the object needs an LE loader fixup.
    (work / "entry.asm").write_text(
        "section .text\nglobal generated\ngenerated: db 0\n", encoding="ascii"
    )
    subprocess.run(["nasm", "-f", "elf32", "entry.asm", "-o", "entry.o"], cwd=work, check=True)
    app = link([startup, compile_c(work, "runtime"), (work / "entry.o").read_bytes()], 0)
    base = len(app.text) - 1
    assert app.symbols["generated"] == (TEXT, base)
    # Keep the extender and runtime once. Only the LE page tables change
    # with program size. Small programs shouldn't use 128 KiB of floppy space.
    program = work / "BLOODAPP.EXE"
    blocks = {}
    layouts = []
    for capacity in (4096, 16384, 65536, CAPACITY):
        app.text.extend(bytes(base + capacity - len(app.text)))
        write_exe(app, program, 256 << 10)
        data = program.read_bytes()
        le = struct.unpack_from("<I", data, 0x3C)[0]
        text = struct.unpack_from("<I", data, le + 128)[0]
        names = struct.unpack_from("<I", data, le + 88)[0]
        assert data[le + names : le + names + 9] == b"\x08BLOODAPP"
        shared = {
            "stub": data[:le],
            "runtime": data[text : text + base],
            "suffix": data[text + base + capacity :],
        }
        for key, value in shared.items():
            if blocks.setdefault(key, value) != value:
                raise ValueError(f"LE layout changed the shared {key} bytes")
        key = f"header{capacity}"
        blocks[key] = data[le:text]
        layouts.append(f"{{{key}, sizeof {key}, {names}, {capacity}}}")
    with (work / "program.h").open("w", encoding="ascii") as header:
        for name, (section, pos) in app.symbols.items():
            if name.startswith("rt_") or name == "dos_trap":
                assert section == TEXT
                print(f"#define {name} ({pos - base})", file=header)
        print(f"#define CAPACITY {CAPACITY}", file=header)
        for name, block in blocks.items():
            print(f"static unsigned char {name}[] = {{", file=header)
            for i in range(0, len(block), 32):
                print(",".join(map(str, block[i : i + 32])) + ",", file=header)
            print("};", file=header)
        print("static const struct Layout layouts[] = {", file=header)
        print(",\n".join(layouts), file=header)
        print("};", file=header)


def build(output: Path) -> None:
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        startup = assemble(work, False)
        template(work, startup)
        compiler = link([startup, compile_c(work, "compiler")], 0)
        output.parent.mkdir(parents=True, exist_ok=True)
        write_exe(compiler, output, 512 << 10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", type=Path, default=ROOT / "build/dos/BLOOD.EXE")
    build(parser.parse_args().o)
