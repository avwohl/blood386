# Blood test programs

After the compiler and runtime tests, exercise the port with larger programs.
For each item, look first for an existing Blood implementation, check its
license and record the source and revision. Write a Blood program where
none is available. Keep all DOS I/O on the main thread.

- [ ] **SFTP** — Transfer a binary file in both directions against a local
  test server. Compare the bytes and check missing-file errors.
- [ ] **SSH** — Connect to a local test server, verify its host key, run a
  command and check stdout, stderr and exit status. Test rejection of a
  changed host key.
- [ ] **wget** — Fetch text and binary files from a local HTTP server.
  Cover redirects, missing files and transfers larger than 64 KiB.
- [ ] **Rogue** — Exercise keyboard input and text display with a repeatable
  sequence of dungeon moves.
- [ ] **Sokoban** — Replay a short solution and check legal pushes, blocked
  moves, undo and the final board.
- [ ] **Advent** — Replay a short command transcript and check room
  descriptions, inventory and save/restore.
- [ ] **Sudoku** — Read and write common puzzle formats, including 81-cell
  strings with dots or zeros for blanks and multiline grids. Support URL
  encoding and decoding. Test round trips, invalid puzzles and known solutions.

The network programs need a DOS networking interface. SSH and SFTP also
need an SSH implementation. Use local fixtures and disposable credentials.
