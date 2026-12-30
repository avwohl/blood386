"""Verify a built release, including installation with the FreeDOS tools."""

import gzip
import hashlib
import os
import re
import tarfile
import zipfile
import zlib
from io import BytesIO
from pathlib import Path

import pytest

EXAMPLES = {"HELLO", "ARGS", "WC", "DIVIDE", "CLOCK", "TASKS", "FILES"}
TESTS = {"CONSOLE", "SUDOKU", "PROBE", "STREAMS", "TRAP", "TRANSFER", "NETTEST"}
TEST_DIR = "DEVEL/BLOOD386/TESTS/"


@pytest.fixture(scope="module")
def release():
    if not os.environ.get("BLOOD386_RELEASE"):
        pytest.skip("set BLOOD386_RELEASE to the output of tools/release.py --iso")
    return Path(os.environ["BLOOD386_RELEASE"]).resolve()


def test_release(release):
    import pycdlib

    hashes = (release / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    for line in hashes:
        digest, name = line.split()
        assert hashlib.sha256((release / name).read_bytes()).hexdigest() == digest
    with zipfile.ZipFile(release / "B386REPO.ZIP") as repo:
        media = {name: repo.read(name) for name in repo.namelist()}
    iso = pycdlib.PyCdlib()
    iso.open(str(release / "BLOOD386.ISO"))
    try:
        for name, data in media.items():
            buf = BytesIO()
            iso.get_file_from_iso_fp(buf, iso_path=f"/{name};1")
            assert buf.getvalue() == data
    finally:
        iso.close()
    payload = (release / "BLOOD386.ZIP").read_bytes()
    assert media["PACKAGES/DEVEL/BLOOD386.ZIP"] == payload
    index = media["PACKAGES/DEVEL/INDEX.LST"]
    assert gzip.decompress(media["PACKAGES/DEVEL/INDEX.GZ"]) == index
    header, entry = index.decode("ascii").splitlines()
    assert header.startswith("FD-REPOv1\t") and header.endswith("\tdevel\t1")
    name, version, _, crc = entry.split("\t")
    assert name == "blood386" and crc == f"{zlib.crc32(payload):08X}"
    with zipfile.ZipFile(BytesIO(payload)) as package:
        assert package.testzip() is None
        for item in package.infolist():
            assert item.compress_type == zipfile.ZIP_DEFLATED
            for part in item.filename.split("/"):
                assert re.fullmatch(r"[A-Z0-9_]{1,8}(\.[A-Z0-9_]{1,3})?", part)
        lsm = package.read("APPINFO/BLOOD386.LSM")
        assert media["PACKAGES/PKG_INFO/BLOOD386.LSM"] == lsm
        assert lsm.startswith(b"Begin3\r\n") and lsm.endswith(b"End\r\n")
        assert f"Version:        {version}\r\n".encode() in lsm
        listing = media["PACKAGES/PKG_INFO/BLOOD386.LST"].decode("ascii").splitlines()
        assert listing == [path.replace("/", "\\") for path in package.namelist()]
        source = (release / f"blood386-{version}.tar.gz").read_bytes()
        assert package.read("SOURCE/BLOOD386/B386.TGZ") == source
        expected = {f"DEVEL/BLOOD386/{name}.EXE" for name in EXAMPLES | {"BLOOD"}}
        expected.update(f"{TEST_DIR}{name}.EXE" for name in TESTS)
        assert {p for p in package.namelist() if p.endswith(".EXE")} == expected
        for exe in expected:
            assert package.read(exe).startswith(b"MZ")
        if os.environ.get("BLOOD386_NETWORK"):
            assert (
                package.read(TEST_DIR + "NETTEST.EXE")
                == Path(os.environ["BLOOD386_NETWORK"]).read_bytes()
            )
        root = Path(__file__).resolve().parents[1]
        for name in EXAMPLES:
            text = (root / "examples" / name.lower() / "main.blood").read_text(encoding="utf-8")
            assert (
                package.read(f"DEVEL/BLOOD386/EXAMPLES/{name}.BLD")
                == text.replace("\n", "\r\n").encode()
            )
        assert b"BLOOD DEMO.BLD" in package.read("DEVEL/BLOOD386/COMPILER.TXT")
        with zipfile.ZipFile(release / "BLOODDOS.ZIP") as portable:
            for name in ["BLOOD.EXE", "COMPILER.TXT", *(f"EXAMPLES/{n}.BLD" for n in EXAMPLES)]:
                assert portable.read(name) == package.read("DEVEL/BLOOD386/" + name)
            for name in ("LICENSE.TXT", "DOS32A.TXT"):
                assert portable.read(name) == package.read("DOC/BLOOD386/" + name)
        guide = (root / "docs/dos-tests.txt").read_text(encoding="ascii")
        assert package.read(TEST_DIR + "README.TXT") == media["TESTS.TXT"]
        assert media["TESTS.TXT"] == guide.replace("\n", "\r\n").encode("ascii")
        for name in (
            "RUNTESTS.BAT",
            "ROGUE.IN",
            "SOKOBAN.IN",
            "ADVENT.IN",
            "RESTORE.IN",
            "SUDOKU.IN",
        ):
            text = (root / "tests/replay" / name).read_text(encoding="ascii")
            assert package.read(TEST_DIR + name) == text.replace("\n", "\r\n").encode("ascii")
        for name in ("README.TXT", "DEVEL/BLOOD386/README.TXT", TEST_DIR + "README.TXT"):
            text = media[name] if name in media else package.read(name)
            assert b"RUNTESTS" in text and b"Sudoku" in text
        with tarfile.open(fileobj=BytesIO(source)) as src:
            for name in (
                "compiler/compiler.c",
                "compiler/runtime.c",
                "tools/build_compiler.py",
                "docs/compiler.txt",
                "docs/dos-tests.txt",
                "docs/network.md",
                "native/main.blood",
                "tests/replay/RUNTESTS.BAT",
                "tests/transfer/sftp.blood",
            ):
                assert src.getmember(f"blood386-{version}/{name}").size
        for doc in (
            "LICENSE",
            "BLOOD",
            "DOS32A",
            "NOTICES",
            "UNICODE",
            "MPPORT",
            "LWIP",
            "LIBSSH2",
            "MBEDTLS",
        ):
            assert package.read(f"DOC/BLOOD386/{doc}.TXT")
    with zipfile.ZipFile(release / f"blood386-{version}-py3-none-any.whl") as wheel:
        assert wheel.read("blood386/dos.asm")
        assert wheel.read(f"blood386-{version}.dist-info/licenses/LICENSE")


@pytest.mark.parametrize("mode", ["direct", "index", "iso", "directory"])
def test_install(release, mode, dosbox, tmp_path):
    if not os.environ.get("FDNPKG_ZIP"):
        pytest.skip("set FDNPKG_ZIP to the FreeDOS fdnpkg.zip")
    bindir = tmp_path / "FREEDOS" / "BIN"
    bindir.mkdir(parents=True)
    with zipfile.ZipFile(os.environ["FDNPKG_ZIP"]) as tools:
        for name in ("FDINST.EXE", "FDNPKG.CFG"):
            (bindir / name).write_bytes(tools.read("BIN/" + name))
    commands = [
        "@echo off",
        r"set DOSDIR=C:\FREEDOS",
        r"set TEMP=C:\FREEDOS",
        r"set PATH=C:\FREEDOS\BIN;%PATH%",
        "set DOS32A=/NOWARN:9004",
    ]
    iso = None
    if mode == "direct":
        (tmp_path / "BLOOD386.ZIP").write_bytes((release / "BLOOD386.ZIP").read_bytes())
        commands.append("fdinst install BLOOD386.ZIP")
    elif mode == "index":
        iso = release / "BLOOD386.ISO"
        with zipfile.ZipFile(os.environ["FDNPKG_ZIP"]) as tools:
            (bindir / "FDNPKG.EXE").write_bytes(tools.read("BIN/FDNPKG.EXE"))
        (bindir / "FDNPKG.CFG").write_bytes(
            b"dir devel C:\\DEVEL\r\ninstallsources 0\r\nREPO D:\\PACKAGES\\DEVEL\r\n"
        )
        commands.append("fdnpkg install blood386")
    else:
        if not os.environ.get("FDIMPLES_ZIP"):
            pytest.skip("set FDIMPLES_ZIP and use DOSBox Staging for AUTOTYPE")
        with zipfile.ZipFile(os.environ["FDIMPLES_ZIP"]) as tools:
            (bindir / "FDIMPLES.EXE").write_bytes(tools.read("BIN/FDIMPLES.EXE"))
        if mode == "iso":
            iso = release / "BLOOD386.ISO"
            root = "D:"
        else:
            with zipfile.ZipFile(release / "B386REPO.ZIP") as repo:
                repo.extractall(tmp_path / "MEDIA")
            root = r"C:\MEDIA"
        commands.extend(
            ["autotype -w 1 -p 0.2 tab space tab tab enter", rf"fdimples {root}\PACKAGES"]
        )
    commands.extend(
        [
            "if errorlevel 1 goto fail",
            r"if not exist C:\FREEDOS\PACKAGES\BLOOD386.LST goto fail",
            r"if not exist C:\FREEDOS\DOC\BLOOD386\LICENSE.TXT goto fail",
            r"set PATH=C:\DEVEL\BLOOD386;%PATH%",
            r"blood C:\DEVEL\BLOOD386\EXAMPLES\HELLO.BLD -o DEMO.EXE",
            "if errorlevel 1 goto fail",
            "demo > DEMO.OUT",
            "hello > HELLO.OUT",
            'args hi "two words" > ARGS.OUT',
            "wc < HELLO.OUT > WC.OUT",
            "divide -90000000003 7 > DIV.OUT",
            "clock > CLOCK.OUT",
            "tasks > TASKS.OUT",
            "files > FILES.OUT",
            r"cd \DEVEL\BLOOD386\TESTS",
            *[f"if not exist {name}.EXE goto fail" for name in sorted(TESTS)],
            # DOSBox's CALL restores stdout before the batch starts.
            r"command /c RUNTESTS.BAT > C:\TESTS.OUT",
            "if exist BEACON.SAV goto fail",
            "if exist COPY.BIN goto fail",
            "cd \\",
            "fdinst remove BLOOD386",
            "if errorlevel 1 goto fail",
            r"if exist C:\DEVEL\BLOOD386\HELLO.EXE goto fail",
            r"if exist C:\DEVEL\BLOOD386\BLOOD.EXE goto fail",
            *[rf"if exist C:\DEVEL\BLOOD386\TESTS\{name}.EXE goto fail" for name in sorted(TESTS)],
            r"if exist C:\FREEDOS\PACKAGES\BLOOD386.LST goto fail",
            "echo success > PASS.TXT",
            ":fail",
            "exit",
        ]
    )
    (tmp_path / "RUN.BAT").write_bytes(("\r\n".join(commands) + "\r\n").encode("ascii"))
    files = dosbox(tmp_path, iso=iso)
    assert "PASS.TXT" in files
    transcript = files["TESTS.OUT"].read_bytes()
    assert b"Offline tests passed." in transcript
    for text in (b"escaped", b"delivered", b"Beacon. The bay glows.", b"Dos386"):
        assert text in transcript
    hello = b"Hello from Blood on a 386!\r\n"
    assert files["DEMO.OUT"].read_bytes() == hello
    assert files["HELLO.OUT"].read_bytes() == hello
    assert files["ARGS.OUT"].read_bytes() == b"[hi]\r\n[two words]\r\n"
    assert files["WC.OUT"].read_bytes() == f"1 lines, {len(hello)} bytes\r\n".encode()
    assert files["DIV.OUT"].read_bytes() == b"-12857142857 remainder -4\r\n"
    assert files["CLOCK.OUT"].read_bytes() == b"DOS clock ticked\r\n"
    assert files["TASKS.OUT"].read_bytes() == b"task 3\r\ntask 4\r\nwidth=1 sum=25\r\n"
    assert (
        files["FILES.OUT"].read_bytes() == files["DEMO.TXT"].read_bytes() == b"Blood file I/O\r\n"
    )
