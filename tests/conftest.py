"""Run a DOS batch file in a dedicated directory with a 386 CPU."""

import os
import shutil
import struct
import subprocess
import zipfile
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pytest

from blood386.cli import assemble, frontend
from blood386.link import flat_image, link, write_exe


@dataclass
class Application:
    exe: Path
    text: bytes
    raw: bytes


@pytest.fixture(scope="session")
def application(tmp_path_factory):
    """Build each integration program once for both DOS/32A and the flat emulator."""

    tests = Path(__file__).resolve().parent
    folder = tmp_path_factory.mktemp("dos")
    runtime = assemble(folder, False)
    flat = assemble(folder, True)

    @cache
    def build(name):
        package = tests / name
        if not package.is_dir():
            package = tests.parent / "examples" / name
        app = frontend(package, None, tmp_path_factory.mktemp(name))
        image = link([runtime, app], 2 << 20)
        exe = folder / f"{name.upper()}.EXE"
        write_exe(image, exe, 256 << 10)
        return Application(exe, image.text, flat_image(link([flat, app], 2 << 20)))

    return build


@pytest.fixture
def dosbox():
    exe = os.environ.get("DOSBOX") or shutil.which("dosbox")
    if not exe:
        pytest.skip("set DOSBOX to run the DOS/32A boot test")

    def run(folder, *, iso=None):
        mount = f'imgmount d "{iso}" -t iso\n' if iso else ""
        config = folder / "DOSBOX.CONF"
        config.write_text(
            "[sdl]\nfullscreen=false\n[cpu]\ncore=normal\ncputype=386\ncycles=50000\n"
            f'[autoexec]\nmount c "{folder}"\n{mount}c:\nrun.bat\nexit\n',
            encoding="utf-8",
        )
        cmd = [exe, "-conf", str(config)]
        if os.name == "nt":  # DOSBox Staging's SDL2 dummy video driver
            cmd += ["-noprimaryconf", "-nolocalconf", "-set", "output=texture"]
        subprocess.run(
            cmd,
            cwd=folder,
            timeout=45,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env=dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"),
        )
        return {p.name.upper(): p for p in folder.iterdir()}

    return run


def install_disk(folder, package):
    """Create a disposable FAT16 C: with the add-on ZIP at its root."""
    # One partition, 64 cylinders of 16 heads x 63 sectors less the MBR track.
    start = 63
    sectors = 64 * 16 * 63 - start
    mbr = bytearray(512)
    struct.pack_into("<B3sB3sII", mbr, 446, 0, b"\1\1\0", 6, bytes([15, 63, 63]), start, sectors)
    mbr[510:] = b"\x55\xaa"
    with (folder / "target.img").open("wb") as disk:
        disk.write(mbr)
        disk.truncate((start + sectors) * 512)
    partition = f"target.img@@{start * 512}"
    subprocess.run(
        [
            "mformat",
            "-i",
            partition,
            "-h",
            "16",
            "-s",
            "63",
            "-c",
            "8",  # 4 KiB clusters keep FAT updates cheap during installation.
            "-T",
            str(sectors),
            "-H",
            str(start),
            "::",
        ],
        cwd=folder,
        check=True,
    )
    shutil.copyfile(package, folder / "BLOOD386.ZIP")
    subprocess.run(["mcopy", "-i", partition, "BLOOD386.ZIP", "::"], cwd=folder, check=True)


@pytest.fixture
def freedos(tmp_path):
    """Boot FreeDOS from a disposable FAT12 floppy, then inspect the disk."""
    archive = os.environ.get("FREEDOS_ZIP")
    if not archive:
        pytest.skip("set FREEDOS_ZIP to the FreeDOS 1.4 Floppy Edition archive")

    def run(inputs, expected, *, package=None, network=False):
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
            ["mcopy", "-i", source, "::KERNEL.SYS", "::FREEDOS/BIN/COMMAND.COM", "."],
            cwd=tmp_path,
            check=True,
        )
        (tmp_path / "FDCONFIG.SYS").write_bytes(
            b"FILES=40\r\nSHELL=A:\\COMMAND.COM A:\\ /E:2048 /P=A:\\RUN.BAT\r\n"
        )
        # Signal completion through QEMU's isa-debug-exit port.
        (tmp_path / "DONE.COM").write_bytes(b"\xba\xf4\x00\xb0\x2a\xee\xf4")
        # A Windows drive letter in a source argument looks like a DOS drive to mtools.
        files = ["KERNEL.SYS", "COMMAND.COM", "FDCONFIG.SYS", "RUN.BAT", "DONE.COM"]
        for item in inputs:
            path = Path(item)
            if path.is_absolute() and path.parent != tmp_path:
                shutil.copy(path, tmp_path)
            files.append(path.name)
        drives = []
        if package:
            install_disk(tmp_path, package)
            drives = ["-drive", "file=target.img,format=raw,if=ide,index=0"]
        subprocess.run(["mcopy", "-i", disk, *files, "::"], cwd=tmp_path, check=True, timeout=30)
        nic = ["-nic", "none"]
        if network:
            nic = [
                "-netdev",
                "user,id=guest",
                "-device",
                "ne2k_isa,netdev=guest,iobase=0x300,irq=9",
                "-rtc",
                "base=utc",
            ]
        result = subprocess.run(
            [
                os.environ.get("QEMU", "qemu-system-i386"),
                "-cpu",
                "486",
                "-m",
                "16",
                "-drive",
                "file=test.img,format=raw,if=floppy",
                *drives,
                "-boot",
                "a",
                *nic,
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
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
            timeout=240 if package else 90,
        )
        assert result.returncode == 2 * 42 + 1
        subprocess.run(["mdir", "-i", disk, "::"], check=True)
        if package:
            subprocess.run(["mcopy", "-i", disk, "::INST.LOG", "-"], check=True)
        if network:
            subprocess.run(["mcopy", "-i", disk, "::ERR.TXT", "-"], check=True)
            names = subprocess.check_output(["mdir", "-i", disk, "-b", "::"]).splitlines()
            return {
                name: subprocess.check_output(["mcopy", "-i", disk, "::" + name, "-"])
                for name in ("OUT.TXT", "ERR.TXT", "PASS.TXT", "NET.RND", "GET.BIN")
                if any(entry.upper().endswith(b"/" + name.encode()) for entry in names)
            }
        for name, data in expected.items():
            assert subprocess.check_output(["mcopy", "-i", disk, "::" + name, "-"]) == data
        subprocess.run(["mcopy", "-i", disk, "::PASS.TXT", "-"], check=True)

    return run


@pytest.fixture(scope="session")
def network_exe():
    if not os.environ.get("BLOOD386_NETWORK"):
        pytest.skip("set BLOOD386_NETWORK to the native NETTEST.EXE")
    exe = Path(os.environ["BLOOD386_NETWORK"]).resolve()
    assert exe.is_file()
    return exe
