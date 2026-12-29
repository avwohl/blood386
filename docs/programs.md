# Tested programs

The [FreeDOS add-on](install.md) contains these seven programs. Run the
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

## Other tests

* [The upstream example tests](../tests/test_upstream.py) exercise 52 cases
  from [Blood 0.0.25](https://github.com/anomalyco/blood/tree/v0.0.25/skills/blood/examples)
  in 16 DOSBox executables. They cover byte buffers, integer operations,
  command-line parsing, error handling, in-memory files and more. The kqueue
  cases test protocol parsing only. DOS networking is unsupported.
* [The binary stream test](../tests/streams/main.blood) checks all 131,328
  bytes through DOS redirection and exclusive file creation. The
  [trap test](../tests/trap/main.blood) checks the runtime failure exit code.
  These tests run under DOSBox and FreeDOS 1.4 in QEMU.
* [The installer tests](../tests/test_media.py) use FDNPKG 0.99.7a, its
  FDINST utility and FDIMPLES 0.11.9 in DOSBox Staging. They check installation,
  program output and removal with the actual release files.

The [application backlog](../TODO.md) lists proposed tests. Those programs
are outside this release.
