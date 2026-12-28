"""Blood package to DOS executable, or a test run in uc386's emulator."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .backend import compile_ir
from .link import flat_image, link, write_exe

BLOOD_VERSION = "0.0.25"


def require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise ValueError(f"{name} was not found on PATH")
    return str(Path(path).resolve())


def frontend(package: Path, entry: str | None, work: Path) -> bytes:
    if not (package / "package.blood").is_file():
        raise ValueError(f"expected a package.blood in {package}")
    blood = require_tool("blood")
    version = subprocess.check_output([blood, "--version"], text=True).split()
    if version[:2] != ["blood", BLOOD_VERSION]:
        raise ValueError(f"expected Blood {BLOOD_VERSION}, found {' '.join(version)}")
    ir = work / "ir"
    args = [blood, "build"]
    if entry:
        args.append(entry)
    subprocess.run(
        [*args, "--target", "wasm32-wasi", "--emit", "ir", "-o", ir],
        cwd=package,
        env=dict(os.environ, BLOOD_CPU="-mno-simd128"),
        check=True,
        stdout=sys.stderr,
    )
    return compile_ir(ir)


def assemble(work: Path, flat: bool) -> bytes:
    source = Path(__file__).with_name("dos.asm")
    output = work / "dos.o"
    flags = ["-DFLAT"] if flat else []
    subprocess.run([require_tool("nasm"), "-f", "elf32", *flags, source, "-o", output], check=True)
    return output.read_bytes()


def positive_kib(value: str) -> int:
    n = int(value)
    if not 64 <= n <= 65536:
        raise argparse.ArgumentTypeError("expected 64 to 65536 KiB")
    return n


def command_line(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="blood386", description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    build = sub.add_parser("build", help="build a standalone DOS/32A executable")
    run = sub.add_parser("run", help="run in uc386.dos_emu, pass program arguments after --")
    for p in (build, run):
        p.add_argument(
            "package",
            nargs="?",
            type=Path,
            default=Path("."),
            help="Blood package directory (default current directory)",
        )
        p.add_argument("--entry", help="qualified entry function instead of the manifest default")
        p.add_argument(
            "--heap-kib",
            type=positive_kib,
            default=2048,
            help="reserved heap in KiB (default 2048)",
        )
    build.add_argument("-o", "--output", type=Path, help="output path (default PACKAGE.exe)")
    build.add_argument(
        "--stack-kib", type=positive_kib, default=256, help="DOS stack in KiB (default 256)"
    )
    build.add_argument("--flat", type=Path, help="also save a uc386.dos_emu flat image")
    run.add_argument("--stdin", type=Path, help="read program input from this file")
    params = []
    if "--" in argv and argv[0] == "run":
        index = argv.index("--")
        params = argv[index + 1 :]
        argv = argv[:index]
    opts = parser.parse_args(argv)
    opts.params = params
    return opts


def run_flat(raw: bytes, opts: argparse.Namespace) -> int:
    try:
        from uc386 import dos_emu
    except ImportError as exc:
        raise ValueError("install blood386[run] for the emulator") from exc
    data = (
        opts.stdin.read_bytes()
        if opts.stdin
        else (b"" if sys.stdin.isatty() else sys.stdin.buffer.read())
    )
    result = dos_emu.run(
        raw, argv=[opts.package.resolve().name, *opts.params], stdin_bytes=data, fs_mode="strict83"
    )
    for stream, output in ((sys.stdout, result.stdout), (sys.stderr, result.stderr)):
        stream.buffer.write(output.encode("latin1"))
    if result.error or result.timed_out or result.exit_code is None:
        raise ValueError(result.error or "emulation did not finish")
    return result.exit_code


def execute(opts: argparse.Namespace, work: Path) -> int:
    app = frontend(opts.package.resolve(), opts.entry, work)
    heap = opts.heap_kib * 1024
    if opts.action == "run" or opts.flat:
        raw = flat_image(link([assemble(work, True), app], heap))
        if opts.action == "run":
            return run_flat(raw, opts)
    output = opts.output or Path(opts.package.resolve().name + ".exe")
    if opts.flat and opts.flat.resolve() == output.resolve():
        raise ValueError("the flat image must use a separate output file")
    image = link([assemble(work, False), app], heap)
    path = work / "program.exe"
    write_exe(image, path, opts.stack_kib * 1024)
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, output)
    if opts.flat:
        opts.flat.parent.mkdir(parents=True, exist_ok=True)
        opts.flat.write_bytes(raw)
    print(f"{output} ({path.stat().st_size:,} bytes, {len(image.text):,} bytes of code)")
    return 0


def main(argv: list[str] | None = None) -> int:
    opts = command_line(argv if argv is not None else sys.argv[1:])
    try:
        with tempfile.TemporaryDirectory(prefix="blood386-") as folder:
            return execute(opts, Path(folder))
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"blood386: {exc}", file=sys.stderr)
        return 1
