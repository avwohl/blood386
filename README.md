<div align="center">

<img src="docs/blood386.svg" alt="Blood386 chip" width="108">

# Blood386

**Compile [Blood](https://github.com/anomalyco/blood) programs for the Intel 80386 under DOS.**

[![DOS tests](https://github.com/avwohl/blood386/actions/workflows/test.yml/badge.svg)](https://github.com/avwohl/blood386/actions/workflows/test.yml)
[![Blood 0.0.25](https://img.shields.io/badge/Blood-0.0.25-c72c49)](https://github.com/anomalyco/blood/releases/tag/v0.0.25)
![Target 386 DOS](https://img.shields.io/badge/target-386%20DOS-405678)
[![Status experimental](https://img.shields.io/badge/status-experimental-f3ad39)](docs/port.md)

</div>

Blood386 is an experimental cross-compiler. Run it on a modern computer and
copy the resulting `.exe` to DOS. Each program contains native 32-bit x86 code,
Blood's runtime and the DOS/32A extender.

```rust
namespace hello

pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    std.sys.Stdio.write_out("Hello from Blood on a 386!\r\n")?
}
```

## Try it

Install Python 3.11 or later, [NASM](https://www.nasm.us/) and the
[Blood 0.0.25 release](https://github.com/anomalyco/blood/releases/tag/v0.0.25)
for your build machine. Keep Blood's standard library with the compiler.
Make sure `blood --version` and `nasm -v` work in your shell.

From a checkout, in a Python virtual environment, run

```sh
python -m pip install -e ".[run]"
blood386 build examples/hello -o HELLO.EXE
blood386 run examples/hello
```

On Windows, `.\blood386.cmd` runs directly from the checkout. It also
recognizes a Python environment in `.venv`, Blood extracted under `.tools`
and NASM under `.tools\nasm-2.16.03`. It leaves the system PATH unchanged.

To boot the executable in DOSBox, put it in a dedicated directory, mount
that directory as a drive and run `HELLO.EXE`. Allow at least 8 MiB of RAM for
the examples. A separate DOS extender or WebAssembly engine is unnecessary.

On DOS without a mouse driver, DOS/32A can print a mouse warning to stdout
before the program starts. Run `SET DOS32A=/NOWARN:9004` before redirecting
output to a file. This suppresses only the missing mouse warning.

To start a package, use `blood new demo`, edit `demo/main.blood`, then run
`blood386 build demo -o DEMO.EXE`. Blood386 accepts a directory containing
`package.blood`. Use `--entry demo.main` to select a different entry point.

## Examples

| Program | What it exercises |
| --- | --- |
| [hello](examples/hello/main.blood) | DOS standard output |
| [args](examples/args/main.blood) | Quoted arguments, vectors and string interpolation |
| [wc](examples/wc/main.blood) | Redirected input, buffer growth and byte counts |
| [divide](examples/divide/main.blood) | Signed 64-bit division, remainder, stderr and exit codes |
| [files](examples/files/main.blood) | Create, write and read `DEMO.TXT` in the current DOS directory |
| [clock](examples/clock/main.blood) | DOS date, time and a short blocking sleep |
| [tasks](examples/tasks/main.blood) | Two task bodies sharing one DOS thread |

```sh
blood386 run examples/args -- hello "two words"
blood386 run examples/wc --stdin README.md
blood386 run examples/divide -- -90000000003 7
blood386 run examples/tasks
```

The task example prints

```text
task 3
task 4
width=1 sum=25
```

**All DOS I/O runs on the main thread.** Blood's single-threaded
`PoolTasks` executes work inline. A blocking call stops the program until it
returns. Code that needs another task to make progress can deadlock.

## Scope

This independent port uses the upstream compiler for syntax, type checking,
ownership, generics and LLVM IR. Blood386 supplies i386 code generation,
DOS services and executable linking. The compiler runs on the host.
Only part of the standard library works on DOS. See the
[port notes](docs/port.md) for supported operations, limits and test commands.
The [test program backlog](TODO.md) tracks larger applications to try next.

The project uses [upyle](https://github.com/avwohl/pyle) for MZ/LE output
and [uc386](https://github.com/avwohl/uc386) for flat-image tests.
This product uses DOS/32 Advanced DOS Extender technology.
See [DOS/32A's license](docs/licenses/DOS32A.txt) and
[Blood's MIT license](docs/licenses/Blood.txt).
