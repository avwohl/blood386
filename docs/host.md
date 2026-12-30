# Host tools for maintainers

To write and compile a Blood program on FreeDOS, follow the
[FreeDOS instructions](install.md#compile-on-freedos). The commands
here run on a modern computer and are only needed to rebuild the
compiler or cross-compile packages.

## Build BLOOD.EXE from source

With Python 3.11+ and NASM, run these commands from the checkout in a
fresh virtual environment.

```sh
python -m pip install ".[compiler]"
python tools/build_compiler.py
```

The [bootstrap script](../tools/build_compiler.py) builds `build/dos/BLOOD.EXE`
from the [compiler source](../compiler/compiler.c) using Zig's i386 C compiler
and the [DOS/32A linker](../src/blood386/link.py). It does not require an
upstream Blood installation. The [full media build](release.md) also includes
the [examples and test programs](programs.md).

## Install the compiler on a modern computer

This separate [cross-compiler](port.md#host-cross-compiler-build-path)
uses upstream Blood for packages that need features outside the
[native DOS subset](compiler.txt).

1. Install Python 3.11 or later, [NASM](https://www.nasm.us/) and
   [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28)
   for your host. Keep the extracted Blood distribution together, including
   its standard library. Check `blood --version` and `nasm -v`. Blood386
   checks the exact Blood version because the compiler's IR changes.
2. Create a virtual environment with `python -m venv .venv`. Activate it
   with `.venv\Scripts\Activate.ps1` in PowerShell or `. .venv/bin/activate`
   in a POSIX shell.
3. Download the [wheel or source archive](https://github.com/avwohl/blood386/releases/tag/v0.1.0a3).
   In the download directory, run
   `python -m pip install blood386-0.1.0a3-py3-none-any.whl` for this
   build. Use the matching filename for other builds. Or unpack the
   source archive and run `python -m pip install .` from its top directory.
   Pip installs the Python dependencies. The wheel includes the
   [assembler source](../src/blood386/dos.asm) used at link time.

Create a new package, edit `demo/main.blood` and build it.

```sh
blood new demo
blood386 build demo -o DEMO.EXE
```

The input directory must contain `package.blood`. Use `--entry demo.main`
to override the default entry point. Copy the EXE to DOS. Each program
includes its runtime and DOS/32A extender. For DOSBox, mount a dedicated
directory containing the EXE as a drive.

For a checkout, `python -m pip install -e ".[run]"` also enables the
[uc386](https://github.com/avwohl/uc386) emulator. Try `blood386 run examples/hello`.
The [Windows wrapper `blood386.cmd`](../blood386.cmd) recognizes `.venv`, `.tools\bin\blood.exe`
and `.tools\nasm-2.16.03` without changing your system PATH.

This product uses DOS/32 Advanced DOS Extender technology.
Read the [distribution notes](port.md#distribution) before sharing executables.
