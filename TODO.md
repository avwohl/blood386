# DOS application tests

For [compiling programs on FreeDOS](docs/install.md#compile-on-freedos),
start with the [seven editable examples](docs/programs.md#installed-examples).
The full FreeDOS package installs [the tests](docs/programs.md#dos-test-programs)
under `DEVEL\BLOOD386\TESTS`. Run [`RUNTESTS`](tests/replay/RUNTESTS.BAT)
there for the offline examples.
Use the [network setup](docs/network.md) for the transfer tests.

Run these tests from a checkout with the [host toolchain](docs/host.md#install-the-compiler-on-a-modern-computer)
and DOSBox on PATH. On Windows set `DOSBOX` to the DOSBox Staging executable.

```sh
python -m pip install -e ".[test]"
python -m pytest -q -rs tests/test_applications.py tests/test_transfer.py
```

The [native FreeDOS suite](docs/network.md) runs the network scenarios
through QEMU's Ethernet card and also checks HTTPS. It has a separate build.

- [x] [**SFTP**](tests/transfer/sftp.blood#L58) — The [transfer test](tests/test_transfer.py#L224) uploads and
  downloads a 131,328-byte file, checks the missing-file status and closes
  both handles. The test compares the local and server copies byte for byte.
- [x] [**SSH**](tests/transfer/main.blood#L36) — The [exec test](tests/test_transfer.py#L176) requests a fixed
  command and checks separate output streams and exit code 23. Replacing
  the server key at the same address prevents a second command from running.
- [x] [**wget**](tests/transfer/main.blood#L23) — The [HTTP test](tests/test_transfer.py#L73) follows a redirect
  and fetches text and a binary file over 64 KiB. A 404, a redirect loop
  and a truncated response must each leave no output file.
- [x] [**Native networking**](docs/network.md#dos-commands) — [NETTEST](native/main.blood) uses DHCP and
  lwIP with a direct [NE2000 driver](native/ne2000.c) or an INT 60h [packet driver](native/packet.asm). FreeDOS
  tests check TLS certificate identity, SSH host-key pinning, separate
  output streams, exit status and binary SFTP transfers.
- [x] [**Rogue**](tests/console/main.blood#L27) — The [dungeon replay](tests/test_applications.py#L80) reads keys from
  the BIOS keyboard queue and checks every frame through wall collisions,
  key pickup and escape. A [second route](tests/test_applications.py#L73) checks that the exit stays locked
  without the key.
- [x] [**Sokoban**](tests/console/main.blood#L74) — The [warehouse replay](tests/test_applications.py#L118) checks
  pushes, a blocked push, undo, a change of direction and the final board.
- [x] [**Advent**](tests/console/main.blood#L133) — The [save and restore test](tests/test_applications.py#L124) checks room
  descriptions, an inventory puzzle and a save restored by a fresh process.
- [x] [**Sudoku**](tests/sudoku/main.blood) — The [format tests](tests/test_applications.py#L160) round-trip
  dots, zeros, multiline grids and a percent-encoded `?puzzle=` query.
  Tests check known solutions, malformed input, conflicting clues and a
  valid starting grid with no solution.

## Test boundaries

[The console tests](tests/test_applications.py) run in uc386 and DOSBox.
[FreeDOS in QEMU](docs/port.md#build-and-test) replays the console and Sudoku
cases on a bootable floppy. The game scenarios use original maps and text.

[The relay tests](tests/test_transfer.py) run DOS executables in DOSBox.
Blood performs synchronous file I/O on the main thread. The test harness
relays requests and replies through closed files on a temporary drive.
Blood handles [HTTP parsing](tests/transfer/http.blood) and
[SFTP packets](tests/transfer/sftp.blood). Python provides loopback TCP,
and [AsyncSSH](https://github.com/ronf/asyncssh) provides SSH transport,
host-key checks and the local SSH/SFTP server. Keys are generated in memory.
The fixture accepts only a fixed `report` request and runs no system commands.
The stderr check replays the actual SSH replies in uc386.

[The native tests](tests/test_network_dos.py) run TCP/IP, TLS and SSH inside
FreeDOS. The host supplies only the test servers and QEMU's virtual network.
The native client and the relay client use the same Blood HTTP and SFTP code.

## Sources

The application fixtures are original [MIT-licensed](LICENSE) Blood386 code.
The search of [Blood v0.0.28](https://github.com/anomalyco/blood/tree/c3b7430d145ebedb7248e0b92a86780d14c8c211)
found no matching applications. Its [MIT-licensed](docs/licenses/Blood.txt)
[HTTP client](https://github.com/anomalyco/blood/blob/c3b7430d145ebedb7248e0b92a86780d14c8c211/pkg/http/client/live.blood)
needs network and polling services unavailable on DOS. Sudoku uses the
[standard percent codec](https://github.com/anomalyco/blood/blob/c3b7430d145ebedb7248e0b92a86780d14c8c211/std/enc/percent.blood)
from that same revision.
