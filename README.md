# Blood386

[Blood](https://github.com/anomalyco/blood) is a general-purpose language
with compile-time ownership checks. Blood386 is an experimental cross-compiler
that turns Blood packages into standalone 32-bit DOS programs for a 386 or
later. **Build on a modern computer. Run the resulting EXE on DOS.**

## Try it on FreeDOS

Download [BLOOD386.ZIP](https://github.com/avwohl/blood386/releases/download/v0.1.0a1/BLOOD386.ZIP)
and run these commands from the directory containing the ZIP.

```bat
FDINST INSTALL BLOOD386.ZIP
C:\DEVEL\BLOOD386\HELLO
```

The independent add-on includes seven tested programs covering output,
arguments, line counting, division, files, clocks and tasks. Prefer a menu?
[Install with FDIMPLES from the ISO or a directory](docs/install.md#install-with-fdimples).

## Compile your own program

With Python 3.11+, NASM and [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25)
on your PATH, run these commands from the extracted source tree.

```sh
python -m pip install .
blood386 build examples/hello -o HELLO.EXE
```

[Downloads](https://github.com/avwohl/blood386/releases/tag/v0.1.0a1) ·
[Installation](docs/install.md) · [Tested programs](docs/programs.md) ·
[DOS support and limits](docs/port.md) · [Build a release](docs/release.md)

Blood386 is [MIT licensed](LICENSE). This product uses DOS/32 Advanced DOS Extender technology.
See [third-party notices](docs/port.md#distribution).
