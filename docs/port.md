# Port notes

## Native FreeDOS compiler

To [build and run programs on FreeDOS](install.md#compile-on-freedos),
use `BLOOD.EXE` and the [example sources](programs.md#installed-examples).

[BLOOD.EXE](compiler.txt) contains a single-file [Blood compiler](../compiler/compiler.c).
It [tokenizes source](../compiler/lexer.h), collects function signatures, checks the supported
types and service declarations, and [emits 386 instructions](../compiler/emit.h). Function calls
and branches use relative displacements. Each value occupies eight bytes
on the stack. A string holds a pointer and byte count. The generated program
uses [runtime helpers](../compiler/runtime.c) and the same [DOS startup](../src/blood386/dos.asm)
and interrupt routines as the host-built examples.

The [bootstrap script](../tools/build_compiler.py) embeds the bound extender,
runtime and LE page tables in the compiler. At the DOS prompt, the compiler
selects a layout that fits the generated code, sets the module name and
writes the executable. All compiler input comes from the DOS filesystem.
The [boot tests](../tests/test_compiler.py) start with text files and the
compiler, create a new source file in the guest, and run the resulting
programs in FreeDOS and DOSBox.

## Host cross-compiler build path

1. The [driver](../src/blood386/cli.py) runs Blood 0.0.28 with `--target wasm32-wasi --emit ir` and SIMD
   disabled. This selects 32-bit pointers, checked Blood code and the upstream
   single-threaded runtime. The build stops before WebAssembly code generation.
2. [The backend](../src/blood386/backend.py) reads the manifest in a fresh
   temporary directory, adapts the LLVM modules and verifies the linked IR.
   It maps thread-local addresses to process globals and lowers atomic operations
   for one thread. LLVM removes unreachable code and selects i386 instructions.
3. NASM assembles [the host services](../src/blood386/dos.asm) in 386 mode.
   [The linker](../src/blood386/link.py) combines the static ELF objects, resolves
   relative calls and converts absolute addresses to LE loader fixups.
   [upyle](https://github.com/avwohl/pyle) writes the MZ header, bound DOS/32A
   stub and LE payload.
4. On DOS the extender enters protected mode. The startup code copies the PSP
   command tail before setting ES to the flat data selector. It calls Blood's
   generated `main` and returns the low byte of its exit code to DOS.

The LLVM triple `i386-pc-windows-gnu-elf` selects an i386 ABI with eight-byte
alignment for 64-bit numbers and ELF object output. The build uses no Windows
SDK or Windows system calls. The usual i386 SysV layout can put a vector's
length at offset 4 where Blood expects offset 8. LLVM resets the module layout
during object emission, so the target machine must agree with the IR.
Blood's argument reader also expects eight-byte slots for pointers.

LLVM handles instruction selection and peephole optimization.
[**upeep386**](https://github.com/avwohl/upeep386) expects the NASM text and
stack patterns emitted by uc386. Blood386 sends native LLVM object code to
the linker and uses NASM only for handwritten routines.

## Runtime boundaries

| Area | Behavior |
| --- | --- |
| [Scheduling](../examples/tasks/main.blood) | One execution thread. The upstream WASI pool runs tasks inline at width one. DOS interrupts are synchronous. The optional [packet driver](../native/packet.asm) queues frames in real mode. Only the foreground loop enters Blood. |
| [Clocks](../examples/clock/main.blood) | `std.sys.Clock` interprets DOS date and time as UTC. Sleep polls the clock on the main thread. Resolution is usually about 55 ms. A backwards clock adjustment looks like midnight. The flat emulator uses synthetic BIOS ticks. |
| [Input and output](../examples/wc/main.blood) | DOS handles 0, 1 and 2. Reads and writes use INT 21h functions 3Fh and 40h in chunks of at most 32,767 bytes. Programs choose line endings. DOS displays text in its active code page. |
| [Arguments](../examples/args/main.blood) | The DOS PSP holds up to 127 bytes. Spaces and tabs split arguments outside double quotes. No shell escape expansion. |
| [Files](../examples/files/main.blood) | Use DOS paths and 8.3 names. The file example uses `Fs.open(.Truncate)`, `write_all`, close and `read_text`. The stat adapter supplies type, size and link count. Atomic replacement, permissions, directory traversal and durable sync are outside this implementation. |
| Memory | Default reservation of 2 MiB for the heap and 256 KiB for the DOS stack. Blood's allocator can use complete 64 KiB pages up to the reserved end. The stack has no guard page. |
| [Arithmetic](../examples/divide/main.blood) | LLVM uses the 386 integer instruction set. NASM provides signed and unsigned 64-bit division and remainder. Floating-point code may require a 387. The tested examples use integer operations. |
| [Failures](../tests/trap/main.blood) | Blood reports failures and traps through small diagnostic formatters. An unhandled failure returns 1 and a runtime trap returns 101. |
| Foreign calls | `--object` links freestanding i386 ELF objects for declared Blood FFI symbols. See the [C example](network.md#link-a-c-function). Unresolved imports stop the link. |
| Networking | [NETTEST](network.md) adds lwIP and an Ethernet driver to one executable. General Blood socket services and OS threads remain unavailable. Target queries still report WASI. |

Upstream changes its IR and runtime frequently. Updating the compiler requires
reviewing the target layout, allocator, task scheduling and host imports.
The examples are a compatibility sample. They do not establish full language
or standard library conformance. Physical 386 hardware remains untested.

## Build and test

Run these cross-compiler development commands on a modern computer.
For DOS commands, see [Compile on FreeDOS](install.md#compile-on-freedos).

```sh
python -m pip install -e ".[test]"
blood386 build examples/tasks -o build/TASKS.EXE --flat build/tasks.bin --asm build/tasks.s
blood386 build examples/wc --heap-kib 4096 --stack-kib 512 -o build/WC.EXE
python -m pytest -q
```

`--asm` saves LLVM's AT&T assembly listing for the Blood code. The host
services are in the separate NASM source.

`blood386 run` and `--flat` use the uc386 emulator's memory map, argument
registers and virtual filesystem. Files disappear when the emulator exits.
The emulator normalizes CRLF to LF. Pass data through a pipe or `--stdin`.
The flat image must fit below the PSP with room for its environment. BSS starts
at 1 MiB and the top of the heap must fit below 8 MiB.

The tests check [instruction selection and LE headers](../tests/test_programs.py#L32),
[ELF relocations](../tests/test_link.py) and [runtime behavior](../tests/test_runtime.py).
They run the flat images in uc386 and call assembly
helpers under Unicorn with controlled DOS interrupt responses. CI checks
100,000 seeded random operand pairs in addition to boundary cases. Each pair
exercises signed and unsigned quotient and remainder against Python's integer
arithmetic. For a longer run set `BLOOD386_RANDOM_PAIRS=1000000` and run
`python -m pytest -q tests/test_runtime.py`.

The [CI workflow](../.github/workflows/test.yml) enables three additional
checks. Run `python -m pytest -q -rs` to see which ran on your machine.

* Install DOSBox on PATH or set `DOSBOX` to its executable. Use DOSBox
  Staging on Windows. The tests select a 386 CPU and run bound EXEs.
* Set `BLOOD_SOURCE` to a checkout of Blood v0.0.28 containing
  `skills/blood/examples` and `pkg/abi`. The [runner](../tests/test_upstream.py) wraps the 52 test bodies
  in 16 DOS programs with a completion marker. It runs all 16 in DOSBox
  and 15 in uc386. The CLI example exceeds the flat memory map. This tests
  the examples' assertions, including the kqueue example's protocol parsing.
  It does not run a network server or the upstream compiler's full test suite.
* On Linux, install `qemu-system-x86` and `mtools` and set `FREEDOS_ZIP` to
  the [FreeDOS 1.4 Floppy Edition archive](https://download.freedos.org/1.4/FD14-FloppyEdition.zip).
  The tests boot temporary FAT12 disks in QEMU with a 486 CPU and 16 MiB
  of RAM. They check output files and exit codes after the guest shuts down.
  The [installer test](../tests/test_programs.py#L309) uses a disposable FAT16 hard disk
  and checks the installed [Rogue](../tests/console/main.blood#L27),
  [Sokoban](../tests/console/main.blood#L74), [Advent](../tests/console/main.blood#L133),
  [Sudoku](../tests/sudoku/main.blood) and [C interop](../tests/ffi/main.blood) programs.

The [DOS test program list](programs.md#dos-test-programs) links each
scenario to its Blood source. The [native network tests](network.md)
exercise HTTP, HTTPS, SSH and SFTP on FreeDOS. The [DOSBox tests](../tests/test_transfer.py) keep a
separate host relay. The 386 has no `BSWAP` instruction. The Blood backend
redirects LLVM byte swaps to assembly helpers. The optional C build replaces
the same instruction with register exchanges and a rotate. Tests decode the
final executable and check the instructions against the 386 target.

The [binary stream test](../tests/streams/main.blood) runs two tasks at width one. The first reads stdin
and creates a file exclusively. The second checks that another exclusive
create fails, reads the file and copies it to stdout. Both boot environments
compare all 131,328 bytes with the input, including NUL and DOS EOF bytes.
DOS/32A's INT 21h function 5Bh handler discards the new handle. Blood386
uses DPMI to issue the same DOS call in real mode and retrieve the handle.
The flat emulator has a private filesystem and uses an attribute check
followed by create.

## Distribution

The [MIT license](../LICENSE) covers the Blood386 code and examples.
The injected Blood runtime comes from the installed
[Blood release](https://github.com/anomalyco/blood/releases/tag/v0.0.28).
Keep its [MIT notice](licenses/Blood.txt) and applicable upstream
[third-party notices](licenses/Notices.txt), including the
[Unicode license](licenses/Unicode.txt), with distributions. The bound
extender comes from [upyle](https://github.com/avwohl/pyle), a separately
installed GPL-3.0-or-later host dependency.
This product uses DOS/32 Advanced DOS Extender technology.
Include the [DOS/32A notice and conditions](licenses/DOS32A.txt) with distributed executables.
The DOS package also includes the [MicroPython port notice](licenses/MicroPythonPort.txt)
and copies the [network library notices](network.md#implementation-and-sources)
into `DOC\BLOOD386` for `NETTEST.EXE`.
