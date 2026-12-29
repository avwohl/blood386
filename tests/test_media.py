"""Verify a built release, including installation with the FreeDOS tools."""

import gzip
import hashlib
import os
import re
import zipfile
import zlib
from io import BytesIO
from pathlib import Path

import pytest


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
        for doc in ("LICENSE", "BLOOD", "DOS32A", "NOTICES", "UNICODE"):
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
            "hello > HELLO.OUT",
            'args hi "two words" > ARGS.OUT',
            "wc < HELLO.OUT > WC.OUT",
            "divide -90000000003 7 > DIV.OUT",
            "clock > CLOCK.OUT",
            "tasks > TASKS.OUT",
            "files > FILES.OUT",
            "fdinst remove BLOOD386",
            "if errorlevel 1 goto fail",
            r"if exist C:\DEVEL\BLOOD386\HELLO.EXE goto fail",
            r"if exist C:\FREEDOS\PACKAGES\BLOOD386.LST goto fail",
            "echo success > PASS.TXT",
            ":fail",
            "exit",
        ]
    )
    (tmp_path / "RUN.BAT").write_bytes(("\r\n".join(commands) + "\r\n").encode("ascii"))
    files = dosbox(tmp_path, iso=iso)
    assert "PASS.TXT" in files
    hello = b"Hello from Blood on a 386!\r\n"
    assert files["HELLO.OUT"].read_bytes() == hello
    assert files["ARGS.OUT"].read_bytes() == b"[hi]\r\n[two words]\r\n"
    assert files["WC.OUT"].read_bytes() == f"1 lines, {len(hello)} bytes\r\n".encode()
    assert files["DIV.OUT"].read_bytes() == b"-12857142857 remainder -4\r\n"
    assert files["CLOCK.OUT"].read_bytes() == b"DOS clock ticked\r\n"
    assert files["TASKS.OUT"].read_bytes() == b"task 3\r\ntask 4\r\nwidth=1 sum=25\r\n"
    assert (
        files["FILES.OUT"].read_bytes() == files["DEMO.TXT"].read_bytes() == b"Blood file I/O\r\n"
    )
