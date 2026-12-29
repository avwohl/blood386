# Blood386

[Blood](https://github.com/anomalyco/blood) is a general-purpose language
with compile-time ownership checks. Blood386 is an experimental cross-compiler
that turns Blood packages into standalone 32-bit DOS programs for a 386 or
later. **Build on a modern computer. Run the resulting EXE on DOS.**

## Try it on FreeDOS

Use `BLOOD386.ZIP` from the [current build](docs/release.md) for the examples
and tests. The [published 0.1.0a1 package](https://github.com/avwohl/blood386/releases/tag/v0.1.0a1)
includes the examples only. Run these commands from the ZIP directory.

```bat
FDINST INSTALL BLOOD386.ZIP
C:\DEVEL\BLOOD386\HELLO
```

The add-on includes [seven examples](docs/programs.md) — `HELLO`, `ARGS`,
`WC`, `DIVIDE`, `TASKS`, `CLOCK` and `FILES`. Prefer a menu?
[Install with FDIMPLES from the ISO or a directory](docs/install.md#install-with-fdimples).

## Compile your own program

With Python 3.11+, NASM and [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25)
on your PATH, run these commands from the extracted source tree.

```sh
python -m pip install .
blood386 build examples/hello -o HELLO.EXE
```

## DOS test programs

In 0.1.0a2, change to `C:\DEVEL\BLOOD386\TESTS` and run `RUNTESTS` for the
[offline tests](docs/programs.md#dos-test-programs). Network tests need a test server.

* **Rogue**, **Sokoban** and **Advent** replay short, original game scenarios.
* **Sudoku** reads, converts and solves puzzles.
* **wget** (HTTP and HTTPS), **SSH** and **SFTP** run over
  [native TCP/IP in FreeDOS](docs/network.md) with local test servers.
* **Streams** and **Trap** check binary I/O and assertion failures.
* **C interop** checks that a linked C function can read and write Blood byte slices.

[Downloads](https://github.com/avwohl/blood386/releases) ·
[Installation](docs/install.md) · [Run the application tests](TODO.md) ·
[DOS support and limits](docs/port.md) · [Build a release](docs/release.md)

Blood386 is [MIT licensed](LICENSE). This product uses DOS/32 Advanced DOS Extender technology.
See [third-party notices](docs/port.md#distribution).
