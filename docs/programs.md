# Tested programs

## Installed examples

The [FreeDOS add-on](install.md) contains these seven examples. Run the
commands in the installed `BLOOD386` directory. Each name links to the
Blood source used to build the executable.

| Program | DOS command | What to expect |
| --- | --- | --- |
| [Hello](../examples/hello/main.blood) | `HELLO` | `Hello from Blood on a 386!` |
| [Arguments](../examples/args/main.blood) | `ARGS hi "two words"` | Two lines, `[hi]` and `[two words]` |
| [Line count](../examples/wc/main.blood) | `WC < README.TXT` | Number of line feeds and bytes in the file |
| [Division](../examples/divide/main.blood) | `DIVIDE -90000000003 7` | `-12857142857 remainder -4`, using signed 64-bit arithmetic |
| [Tasks](../examples/tasks/main.blood) | `TASKS` | Two task messages followed by `width=1 sum=25` |
| [Clock](../examples/clock/main.blood) | `CLOCK` | `DOS clock ticked` after a short sleep |
| [File I/O](../examples/files/main.blood) | `FILES` | **Creates or replaces `DEMO.TXT`** in the current directory and reads it back |

Without a mouse driver, DOS/32A may put warning 9004 in redirected output.
Run `SET DOS32A=/NOWARN:9004` in that DOS session to suppress that warning.

All DOS I/O runs on the main thread. Blood's task pool runs tasks inline,
so a blocking call can stall other tasks. Code that requires another task
to make progress can deadlock. See the [port notes](port.md) for other limits.

## DOS test programs

The 0.1.0a2 ZIP and ISO install seven more executables under
`C:\DEVEL\BLOOD386\TESTS`. Change to that directory and run `RUNTESTS`
for the offline scenarios or try individual commands below. Rogue,
Sokoban and Advent use short scenarios with original maps and text.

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

| Test | Executable and mode | What the test checks |
| --- | --- | --- |
| [Rogue](../tests/console/main.blood) | `CONSOLE.EXE rogue` | Reads the BIOS keyboard queue and checks each screen as the player hits walls, picks up a key and escapes. The exit stays locked without the key. |
| [Sokoban](../tests/console/main.blood) | `CONSOLE.EXE sokoban` | Pushes a crate, tries a blocked push, undoes a move and checks the final board. |
| [Advent](../tests/console/main.blood) | `CONSOLE.EXE advent` | Checks room descriptions and inventory, saves to `BEACON.SAV` and restores the game in a new process. |
| [Sudoku](../tests/sudoku/main.blood) | `SUDOKU.EXE` | Converts between dots, zeros, multiline grids and URL queries. Checks known solutions, invalid clues and an unsolvable puzzle. |
| [wget](../tests/transfer/main.blood) | `TRANSFER.EXE wget` | Downloads text and binary data over HTTP, follows a redirect and rejects a 404, a redirect loop and a truncated response. |
| [SSH](../tests/transfer/main.blood) | `TRANSFER.EXE ssh` | Checks stdout, stderr and exit status for a fixed command. A changed host key prevents the command from running again. |
| [SFTP](../tests/transfer/sftp.blood) | `TRANSFER.EXE sftp` | Uploads and downloads 131,328 bytes, compares both copies byte for byte and checks the missing-file error. |
| [Native networking](network.md) | `NETTEST.EXE` | Runs HTTP, HTTPS, SSH and SFTP in FreeDOS. Tests DHCP, both Ethernet drivers, certificate validation and SSH host-key checks before authentication. |
| [C interop](../tests/ffi/main.blood) | `PROBE.EXE` | Passes byte slices to a [C function](../tests/ffi/reverse.c) and checks the returned length and reversed output. |
| [Streams](../tests/streams/main.blood) | `STREAMS.EXE` | Copies binary input through `COPY.BIN` to stdout and verifies that exclusive creation fails if the file exists. |
| [Trap](../tests/trap/main.blood) | `TRAP.EXE` | Checks exit code 101 on an assertion failure and a successful exit with one argument. |

Use `NETTEST.EXE` with the [native setup](network.md#dos-commands) for a
real network connection. `TRANSFER.EXE` is for the DOSBox relay harness.
The [application test instructions](../TODO.md) cover running the host
suite. The [console and Sudoku tests](../tests/test_applications.py)
supply the input and compare the output. The [DOSBox tests](../tests/test_transfer.py)
use a host relay for TCP and SSH. The [native tests](../tests/test_network_dos.py)
boot FreeDOS in QEMU and use an emulated Ethernet card. Both clients share
the Blood HTTP parser and SFTP packet code. All test servers run locally.

The [program tests](../tests/test_programs.py) run Streams and Trap under
DOSBox and [FreeDOS 1.4 in QEMU](port.md#build-and-test).

## Other tests

* [The upstream example tests](../tests/test_upstream.py) exercise 52 cases
  from [Blood 0.0.25](https://github.com/anomalyco/blood/tree/v0.0.25/skills/blood/examples)
  in 16 DOSBox executables. They cover byte buffers, integer operations,
  command-line parsing, error handling, in-memory files and more. The kqueue
  cases exercise the protocol parser. The native network suite tests the
  Ethernet and TCP layers separately.
* [The installer tests](../tests/test_media.py) use FDNPKG 0.99.7a, its
  FDINST utility and FDIMPLES 0.11.9 in DOSBox Staging. They check installation,
  program output and removal with the actual release files.
