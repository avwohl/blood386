# Tested programs

## Installed examples

Both [FreeDOS packages](install.md#compile-on-freedos) include seven editable
`.BLD` files. Each filename below links to its Blood source.
At the FreeDOS prompt, start in the directory containing
`BLOOD.EXE` and run `CD EXAMPLES`. The commands below put your new EXEs in
`EXAMPLES`, separate from the full package's prebuilt programs.

| Source | Compile on FreeDOS | Run on FreeDOS | What to expect |
| --- | --- | --- | --- |
| [HELLO.BLD](../examples/hello/main.blood) | `..\BLOOD HELLO.BLD` | `HELLO` | `Hello from Blood on a 386!` |
| [ARGS.BLD](../examples/args/main.blood) | `..\BLOOD ARGS.BLD` | `ARGS hi "two words"` | Two lines, `[hi]` and `[two words]` |
| [WC.BLD](../examples/wc/main.blood) | `..\BLOOD WC.BLD` | `WC < ..\COMPILER.TXT` | Line feeds and bytes in the compiler guide |
| [DIVIDE.BLD](../examples/divide/main.blood) | `..\BLOOD DIVIDE.BLD` | `DIVIDE -90000000003 7` | `-12857142857 remainder -4` |
| [TASKS.BLD](../examples/tasks/main.blood) | `..\BLOOD TASKS.BLD` | `TASKS` | Two task messages followed by `width=1 sum=25` |
| [CLOCK.BLD](../examples/clock/main.blood) | `..\BLOOD CLOCK.BLD` | `CLOCK` | `DOS clock ticked` after a short sleep |
| [FILES.BLD](../examples/files/main.blood) | `..\BLOOD FILES.BLD` | `FILES` | **Creates or replaces `DEMO.TXT`** in the current directory and reads it back |

To change an example, run `EDIT HELLO.BLD`, save your edits and repeat
the two commands in its row. Run `CD ..` to return to the compiler directory.
To start from scratch, follow [Compile your own program](../README.md#compile-your-own-program).

Without a mouse driver, DOS/32A may put warning 9004 in redirected output.
Run `SET DOS32A=/NOWARN:9004` in that DOS session to suppress that warning.

All DOS I/O runs on the main thread. Blood's task pool runs tasks inline,
so a blocking call can stall other tasks. Code that requires another task
to make progress can deadlock. See the [port notes](port.md) for other limits.

## DOS test programs

The [full package](install.md#install-the-package-directly) and
[ISO](install.md#install-with-fdimples) install seven more executables under
`C:\DEVEL\BLOOD386\TESTS`. Change to that directory and run
[`RUNTESTS`](../tests/replay/RUNTESTS.BAT) for the offline scenarios.
The [DOS test guide](dos-tests.txt) lists the keyboard controls and commands.
For a single test, try one of these commands.

```bat
CONSOLE rogue < ROGUE.IN
CONSOLE sokoban < SOKOBAN.IN
CONSOLE advent < ADVENT.IN
CONSOLE advent < RESTORE.IN
SUDOKU solve < SUDOKU.IN
PROBE
```

Advent saves to `BEACON.SAV`. Streams creates `COPY.BIN`. The batch
file checks for both files before running and removes its own copies.
Run `RUNTESTS` before trying the manual save and restore commands.

The test names link to the Blood source. The `.IN` files contain the moves,
commands or puzzle that the batch file supplies to each program.

| Blood source | Executable and mode | What the test checks |
| --- | --- | --- |
| [Rogue](../tests/console/main.blood#L27) | `CONSOLE.EXE rogue` | Replays [ROGUE.IN](../tests/replay/ROGUE.IN) and checks each screen through wall collisions, key pickup and escape. Also checks the BIOS keyboard queue and the locked exit. |
| [Sokoban](../tests/console/main.blood#L74) | `CONSOLE.EXE sokoban` | Replays [SOKOBAN.IN](../tests/replay/SOKOBAN.IN) to push a crate, try a blocked push, undo a move and check the final board. |
| [Advent](../tests/console/main.blood#L133) | `CONSOLE.EXE advent` | [ADVENT.IN](../tests/replay/ADVENT.IN) checks rooms and inventory and saves to `BEACON.SAV`. [RESTORE.IN](../tests/replay/RESTORE.IN) restores the game in a new process. |
| [Sudoku](../tests/sudoku/main.blood) | `SUDOKU.EXE` | Solves [SUDOKU.IN](../tests/replay/SUDOKU.IN). Converts between dots, zeros, multiline grids and URL queries. Checks known solutions, invalid clues and an unsolvable puzzle. |
| [wget](../tests/transfer/main.blood#L23) | `TRANSFER.EXE wget` | Downloads text and binary data over HTTP, follows a redirect and rejects a 404, a redirect loop and a truncated response. |
| [SSH](../tests/transfer/main.blood#L36) | `TRANSFER.EXE ssh` | Checks stdout, stderr and exit status for a fixed command. A changed host key prevents the command from running again. |
| [SFTP](../tests/transfer/sftp.blood#L58) | `TRANSFER.EXE sftp` | Uploads and downloads 131,328 bytes, compares both copies byte for byte and checks the missing-file error. |
| [Native networking](../native/main.blood) | `NETTEST.EXE` | Runs HTTP, HTTPS, SSH and SFTP in FreeDOS. Tests DHCP, both Ethernet drivers, certificate validation and SSH host-key checks before authentication. |
| [C interop](../tests/ffi/main.blood) | `PROBE.EXE` | Passes byte slices to a [C function](../tests/ffi/reverse.c) and checks the returned length and reversed output. |
| [Streams](../tests/streams/main.blood) | `STREAMS.EXE` | Copies binary input through `COPY.BIN` to stdout and verifies that exclusive creation fails if the file exists. |
| [Trap](../tests/trap/main.blood) | `TRAP.EXE` | Checks exit code 101 on an assertion failure and a successful exit with one argument. |

Use `NETTEST.EXE` with the [native setup](network.md#dos-commands) for a
real network connection. [`TRANSFER.EXE`](../tests/transfer/main.blood) is for the DOSBox relay harness.
The [application test instructions](../TODO.md) cover running the host
suite. The [console and Sudoku tests](../tests/test_applications.py)
supply the input and compare the output. The [DOSBox tests](../tests/test_transfer.py)
use a host relay for TCP and SSH. The [native tests](../tests/test_network_dos.py)
boot FreeDOS in QEMU and use an emulated Ethernet card. Both clients share
the Blood [HTTP parser](../tests/transfer/http.blood) and
[SFTP packet code](../tests/transfer/sftp.blood). All test servers run locally.

The [program tests](../tests/test_programs.py) run Streams and Trap under
DOSBox and [FreeDOS 1.4 in QEMU](port.md#build-and-test).

## Other tests

* [The compiler tests](../tests/test_compiler.py) build and run programs
  on FreeDOS, including the [README example](../README.md#compile-your-own-program).
* [The upstream example tests](../tests/test_upstream.py) exercise 52 cases
  from [Blood 0.0.28](https://github.com/anomalyco/blood/tree/v0.0.28/skills/blood/examples)
  in 16 DOSBox executables. They cover byte buffers, integer operations,
  command-line parsing, error handling, in-memory files and more. The kqueue
  cases exercise the protocol parser. The native network suite tests the
  Ethernet and TCP layers separately.
* [The installer tests](../tests/test_media.py) use FDNPKG 0.99.7a, its
  FDINST utility and FDIMPLES 0.11.9 in DOSBox Staging. They check installation,
  program output and removal with the actual release files.
