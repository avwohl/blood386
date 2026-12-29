"""Run a DOS batch file in a dedicated directory with a 386 CPU."""

import os
import shutil
import subprocess

import pytest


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
