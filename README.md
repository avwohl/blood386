# Blood386

**Blood386 is a [Blood](https://github.com/anomalyco/blood) compiler that
runs on FreeDOS.** At the DOS prompt, `BLOOD.EXE` compiles a `.BLD` source
file into a standalone 32-bit DOS executable. Use a 386 or later with
at least 8 MiB of RAM.

## Get started on FreeDOS

Download [**BLOODDOS.ZIP**](https://github.com/avwohl/blood386/releases/download/v0.1.0a3/BLOODDOS.ZIP)
and extract it to `C:\BLOOD`, keeping the `EXAMPLES` directory. The ZIP
contains [`BLOOD.EXE`](docs/port.md#native-freedos-compiler), a [compiler guide](docs/compiler.txt) and
[seven example programs](docs/programs.md#installed-examples).

At the FreeDOS prompt, compile and run the [division example](examples/divide/main.blood).

```bat
C:
CD \BLOOD
BLOOD EXAMPLES\DIVIDE.BLD -o CALC.EXE
CALC 17 5
```

You should see `3 remainder 2`. If you [installed the full FreeDOS package](docs/install.md#install-the-package-directly),
use `CD \DEVEL\BLOOD386` in place of `CD \BLOOD`.

## Compile your own program

In the directory containing `BLOOD.EXE`, open a new source file with
the FreeDOS editor.

```bat
EDIT DEMO.BLD
```

Type this program, then save and exit the editor.

```text
namespace demo

pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    std.sys.Stdio.write_out("Hello from FreeDOS!\r\n")?
}
```

Back at the **FreeDOS prompt**, compile `DEMO.BLD` and run the resulting
`DEMO.EXE`.

```bat
BLOOD DEMO.BLD
DEMO.EXE
```

The program prints `Hello from FreeDOS!`. After each edit, run
`BLOOD DEMO.BLD` again. If the compiler reports a source error, fix it
before running the program. The previous EXE stays in place until the
source compiles successfully.

You can copy `DEMO.EXE` to another DOS computer and run it on its own.
See [COMPILER.TXT](docs/compiler.txt) for the supported subset of Blood
0.0.28. It includes functions, integer arithmetic, strings, loops and
file I/O. The upstream ownership checker and full standard library are
outside this subset.

## DOS test programs

The full [BLOOD386.ZIP](https://github.com/avwohl/blood386/releases/download/v0.1.0a3/BLOOD386.ZIP)
package also includes prebuilt tests.
Change to `C:\DEVEL\BLOOD386\TESTS` and run [`RUNTESTS`](tests/replay/RUNTESTS.BAT)
for the offline tests. See [individual commands and sample inputs](docs/programs.md#dos-test-programs)
to run one test at a time.

* [Rogue](tests/console/main.blood#L27), [Sokoban](tests/console/main.blood#L74)
  and [Advent](tests/console/main.blood#L133) replay short, original game scenarios
  using [recorded moves and commands](tests/replay).
* [Sudoku](tests/sudoku/main.blood) reads, converts and solves puzzles like
  [SUDOKU.IN](tests/replay/SUDOKU.IN).
* [wget](native/main.blood#L53) (HTTP and HTTPS), [SSH](native/main.blood#L37)
  and [SFTP](tests/transfer/sftp.blood#L58) use
  [native TCP/IP in FreeDOS](docs/network.md#dos-commands) with local test servers.
* [Streams](tests/streams/main.blood) and [Trap](tests/trap/main.blood) check binary I/O and assertion failures.
* [C interop](tests/ffi/main.blood) checks that a [linked C function](tests/ffi/reverse.c)
  can read and write Blood byte slices.

[Downloads](https://github.com/avwohl/blood386/releases) ·
[Installation](docs/install.md) · [Examples and test programs](docs/programs.md) ·
[Run the application tests](TODO.md) ·
[Compiler source](compiler/compiler.c) · [DOS support and limits](docs/port.md) ·
[Build a release](docs/release.md)

Blood386 is [MIT licensed](LICENSE). This product uses DOS/32 Advanced DOS Extender technology.
See [third-party notices](docs/port.md#distribution).
