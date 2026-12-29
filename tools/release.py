"""Build the host packages and an independent FreeDOS add-on repository."""

import argparse
import gzip
import hashlib
import subprocess
import sys
import tempfile
import tomllib
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
VERSION = PROJECT["version"]
URL = PROJECT["urls"]["Repository"]
EXAMPLES = ("hello", "args", "wc", "divide", "tasks", "clock", "files")
TESTS = ("console", "sudoku", "streams", "trap", "transfer")
TEST_DIR = "DEVEL/BLOOD386/TESTS/"
DESCRIPTION = "Blood386 examples and DOS tests"


def dos_text(text: str) -> bytes:
    return text.replace("\n", "\r\n").encode("utf-8")


def archive(files: dict[str, bytes], date: datetime) -> bytes:
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w", allowZip64=False) as output:
        for name, content in files.items():
            info = zipfile.ZipInfo(name, date.timetuple()[:6])
            info.create_system = 0  # MS-DOS
            info.external_attr = 0x20  # archive bit
            output.writestr(info, content, zipfile.ZIP_DEFLATED, compresslevel=9)
    return stream.getvalue()


def build_programs(work: Path) -> dict[str, bytes]:
    import build_net

    build_net.build()
    obj = work / "reverse.o"
    subprocess.run(
        [
            build_net.ZIG,
            "cc",
            "-target",
            "x86-freestanding",
            "-mcpu=i386",
            "-Os",
            "-fno-stack-protector",
            "-c",
            ROOT / "tests/ffi/reverse.c",
            "-o",
            obj,
        ],
        check=True,
    )

    def compile_program(name):
        exe = work / (name.upper() + ".EXE")
        directory = "examples" if name in EXAMPLES else "tests"
        package = ROOT / directory / ("ffi" if name == "probe" else name)
        extra = ["--object", obj] if name == "probe" else []
        subprocess.run(
            [sys.executable, "-m", "blood386", "build", package, *extra, "-o", exe],
            cwd=ROOT,
            check=True,
        )
        prefix = "DEVEL/BLOOD386/" if name in EXAMPLES else TEST_DIR
        return prefix + exe.name, exe.read_bytes()

    with ThreadPoolExecutor(max_workers=2) as pool:
        files = dict(pool.map(compile_program, (*EXAMPLES, *TESTS, "probe")))
    files[TEST_DIR + "NETTEST.EXE"] = (build_net.BUILD / "NETTEST.EXE").read_bytes()
    # Ship the notices for the exact library sources used to link NETTEST.
    for dep, name in zip(build_net.DEPS, ("LWIP", "LIBSSH2", "MBEDTLS"), strict=True):
        tree = build_net.source(*dep)
        notice = tree / ("LICENSE" if name == "MBEDTLS" else "COPYING")
        files[f"DOC/BLOOD386/{name}.TXT"] = dos_text(notice.read_text(encoding="utf-8"))
    return files


def make_package(programs: dict[str, bytes], source: Path, date: datetime) -> dict[str, bytes]:
    lsm = f"""Begin3
Title:          Blood386
Version:        {VERSION}
Entered-Date:   {date.date()}
Description:    {DESCRIPTION}
Summary:        Seven examples plus console, Sudoku, networking and runtime
                tests. Build new programs on a modern computer.
Keywords:       Blood, examples, tests, 386, development
Author:         Aaron Wohl
Primary-Site:   {URL}
Platforms:      DOS, 386 or later, 16 MiB RAM recommended
Copying-Policy: MIT License and bundled notices in DOC\\BLOOD386
End
"""
    files = {"APPINFO/BLOOD386.LSM": dos_text(lsm)}
    files.update(programs)
    for path in sorted((ROOT / "tests/replay").iterdir()):
        if path.suffix in (".BAT", ".IN"):
            files[TEST_DIR + path.name] = dos_text(path.read_text(encoding="ascii"))
    files[TEST_DIR + "README.TXT"] = dos_text(
        (ROOT / "docs/dos-tests.txt").read_text(encoding="ascii")
    )
    files["DEVEL/BLOOD386/README.TXT"] = dos_text(
        f"""Blood386 {VERSION} - {DESCRIPTION}
{URL}

Run these commands here. FILES replaces DEMO.TXT in the current directory.
If DOS/32A warns about a missing mouse, use SET DOS32A=/NOWARN:9004
before redirecting output.

HELLO
ARGS hello "two words"
WC < README.TXT
DIVIDE -90000000003 7
TASKS
CLOCK
FILES

For Rogue, Sokoban, Advent, Sudoku and the runtime tests, run
CD TESTS
RUNTESTS
Read README.TXT in TESTS for individual commands, HTTP, HTTPS, SSH and SFTP.

TASKS runs on one thread. CLOCK treats DOS time as UTC.
Build on a modern computer with Python 3.11+, NASM and Blood 0.0.25.
Extract SOURCE\\BLOOD386\\B386.TGZ from the original ZIP for the compiler,
example sources and build instructions. DOS needs only the EXE files.

This product uses DOS/32 Advanced DOS Extender technology.
See DOC\\BLOOD386 for license terms and third-party notices.
"""
    )
    files["DOC/BLOOD386/LICENSE.TXT"] = dos_text((ROOT / "LICENSE").read_text(encoding="utf-8"))
    for name in ("Blood", "DOS32A", "Notices", "Unicode"):
        path = ROOT / "docs" / "licenses" / (name + ".txt")
        files["DOC/BLOOD386/" + path.name.upper()] = dos_text(path.read_text(encoding="utf-8"))
    files["DOC/BLOOD386/MPPORT.TXT"] = dos_text(
        (ROOT / "docs/licenses/MicroPythonPort.txt").read_text(encoding="utf-8")
    )
    files["SOURCE/BLOOD386/B386.TGZ"] = source.read_bytes()
    return files


def repository(files: dict[str, bytes], package: bytes, date: datetime) -> dict[str, bytes]:
    # FDIMPLES searches for DEVEL/INDEX.LST and a sibling PKG_INFO directory.
    index = (
        f"FD-REPOv1\tBuild time: {int(date.timestamp())}\tdevel\t1\n"
        f"blood386\t{VERSION}\t{DESCRIPTION}\t{zlib.crc32(package):08X}\n"
    )
    listing = "".join(name.replace("/", "\\") + "\n" for name in files)
    return {
        "README.TXT": dos_text(
            f"""Blood386 {VERSION} - independent FreeDOS add-on
{URL}

Use your CD or extracted repository drive and path in place of D:\\.
Run FDIMPLES D:\\PACKAGES, select Development, then BLOOD386 with
Space. Tab to OK and press Enter. Or install directly with

FDINST INSTALL D:\\PACKAGES\\DEVEL\\BLOOD386.ZIP

With the default FreeDOS configuration, try
C:\\DEVEL\\BLOOD386\\HELLO
C:
CD \\DEVEL\\BLOOD386\\TESTS
RUNTESTS

See TESTS.TXT on this disk for Rogue, Sokoban, Advent, Sudoku,
HTTP, HTTPS, SSH, SFTP and the runtime tests. To remove the package,
leave the installation directory and use
FDINST REMOVE BLOOD386

The compiler runs on a modern computer. Its source and examples are
inside the package ZIP in SOURCE\\BLOOD386\\B386.TGZ.
This product uses DOS/32 Advanced DOS Extender technology.
"""
        ),
        "TESTS.TXT": files[TEST_DIR + "README.TXT"],
        "PACKAGES/DEVEL/BLOOD386.ZIP": package,
        "PACKAGES/DEVEL/INDEX.LST": dos_text(index),
        "PACKAGES/DEVEL/INDEX.GZ": gzip.compress(dos_text(index), mtime=0),
        "PACKAGES/PKG_INFO/BLOOD386.LSM": files["APPINFO/BLOOD386.LSM"],
        "PACKAGES/PKG_INFO/BLOOD386.LST": dos_text(listing),
    }


def write_iso(path: Path, files: dict[str, bytes]) -> None:
    import pycdlib

    iso = pycdlib.PyCdlib()
    iso.new(interchange_level=1, vol_ident="BLOOD386")
    try:
        for directory in ("/PACKAGES", "/PACKAGES/DEVEL", "/PACKAGES/PKG_INFO"):
            iso.add_directory(iso_path=directory)
        for name, data in files.items():
            iso.add_fp(BytesIO(data), len(data), iso_path=f"/{name};1")
        iso.write(str(path))
    finally:
        iso.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iso", action="store_true", help="also build an ISO 9660 data CD")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "release")
    args = parser.parse_args()
    date = datetime.now(UTC)
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        dist = work / "release"
        programs = build_programs(work)
        subprocess.run(
            [sys.executable, "-m", "build", "--no-isolation", "--outdir", dist],
            cwd=ROOT,
            check=True,
        )
        source = dist / f"blood386-{VERSION}.tar.gz"
        payload = make_package(programs, source, date)
        package = archive(payload, date)
        (dist / "BLOOD386.ZIP").write_bytes(package)
        media = repository(payload, package, date)
        (dist / "B386REPO.ZIP").write_bytes(archive(media, date))
        if args.iso:
            write_iso(dist / "BLOOD386.ISO", media)
        sums = "".join(
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
            for p in sorted(dist.iterdir())
        )
        (dist / "SHA256SUMS").write_bytes(sums.encode("ascii"))
        args.out.mkdir(parents=True, exist_ok=True)
        for artifact in dist.iterdir():
            (args.out / artifact.name).write_bytes(artifact.read_bytes())
        print(f"Built in {args.out}\n{sums}")


if __name__ == "__main__":
    main()
