# Native networking on FreeDOS

[`NETTEST.EXE`](../native/main.blood) is an experimental DOS test client. It runs Ethernet, DHCP,
IPv4, TCP, TLS and SSH in the guest. The host runs local test servers.
The [DOSBox relay tests](../tests/test_transfer.py) remain useful on machines
without a virtual network card. The full FreeDOS package includes both
`NETTEST.EXE` and the relay client [`TRANSFER.EXE`](../tests/transfer/main.blood)
in `DEVEL\BLOOD386\TESTS`.
See the [installation guide](install.md) for the ZIP and ISO downloads.

## Build and test

Use a current source checkout, the [host toolchain](host.md#install-the-compiler-on-a-modern-computer),
Python 3.12, QEMU for i386 and mtools. The first build downloads checksum-pinned
library source archives to `build/native`. The optional Zig package supplies
Clang and LLD. Skip this build step for manual use of the installed executable.

```sh
python -m pip install -e ".[test,network]"
python tools/build_net.py
```

Download the [FreeDOS 1.4 floppy archive](https://download.freedos.org/1.4/FD14-FloppyEdition.zip)
and [Crynwr packet drivers](https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.4/net/crynwr.zip).
Keep both ZIPs intact. Set the paths below to the downloaded files.
[CI](../.github/workflows/test.yml) checks their SHA-256 hashes.

```sh
export FREEDOS_ZIP="$PWD/FD14-FloppyEdition.zip"
export CRYNWR_ZIP="$PWD/crynwr.zip"
export BLOOD386_NETWORK="$PWD/build/native/NETTEST.EXE"
python -m pytest -q -rs tests/test_network_dos.py tests/test_programs.py::test_network_instructions
```

In PowerShell use `$env:FREEDOS_ZIP = "$PWD\FD14-FloppyEdition.zip"` and
the same syntax for the other variables. Put `mdir` and `mcopy` on PATH.
Set `QEMU` if the executable is outside PATH. Omitting `CRYNWR_ZIP` skips
only the packet driver case.

[The tests](../tests/test_network_dos.py) build fresh boot floppies,
start disposable servers on loopback and run a 486 VM with an ISA NE2000.
They download 131,328 bytes, check redirects and incomplete responses,
verify a TLS server's address, reject an unexpected SSH key before password
authentication, check stdout, stderr and exit code 23, and compare SFTP
uploads and downloads. The SFTP test also checks a missing file.
A [separate test](../tests/test_programs.py#L41) decodes the executable's code for 386 compatibility.
Physical 386 hardware remains untested.

## DOS commands

Use an isolated test machine and disposable credentials. The harness creates
the files below automatically. To reproduce a case manually, run one of
these commands with the correct server address and port for your setup.

```bat
NETTEST ne2k wget 10.0.2.2 8080 /data GET.BIN
NETTEST ne2k https 10.0.2.2 8443 /data GET.BIN
NETTEST ne2k ssh 10.0.2.2 2222 tester report
NETTEST ne2k sftp 10.0.2.2 2222 tester
```

* [`ne2k`](../native/ne2000.c) resets and drives an NE2000 at I/O base 300h. Use it only on
  the configured virtual card with no resident driver controlling it.
  For a loaded Ethernet packet driver at INT 60h, replace `ne2k` with
  [`pkt`](../native/packet.asm). The QEMU test loads `NE2000 0x60 9 0x300` first. Both modes
  need a DHCP server. QEMU user networking maps 10.0.2.2 to the host.
* Supply a fresh `NET.RND` with 1,024 bytes from the host OS random
  generator for each invocation. The client consumes and truncates this
  file. Never reuse it or boot a saved disk image with the same seed.
* [`wget`](../native/main.blood#L53) uses plain HTTP. [`https`](../native/secure.c)
  requires a trusted DER certificate in
  `CA.DER`, a matching server identity and a correct UTC clock. The test
  client accepts HTTP/1.x responses with a Content-Length header, follows
  same-server 302 redirects and buffers up to 512 KiB including headers.
  A successful download replaces the destination file.
* [SSH](../native/main.blood#L37) and [SFTP](../tests/transfer/sftp.blood#L58)
  read `HOST.SHA` (32 raw SHA-256 bytes over the trusted SSH
  host public key blob) and `NET.PWD` (the test password with no newline).
  Obtain the pin separately from the test server operator. Supported host
  key types are ECDSA P-256 and RSA with SHA-2 signatures. SSH executes
  one command and returns its DOS exit status. SFTP **overwrites remote
  sample.bin and local GET.BIN** using the contents of `SEND.BIN`.
  The test expects remote `missing.bin` to be absent.
* Transport errors return 255 with a diagnostic on stderr. Codes -1 and -2
  indicate interface and DHCP failures, -7 a timeout, -8 TLS handshake or
  identity failure and -9 a missing or mismatched SSH pin.

## Link a C function

`--object` accepts a freestanding, non-PIC i386 ELF relocatable object.
Repeat it for additional objects. Use Blood's `extern service` and allow
each imported symbol in the [package's `ffi` declaration](../tests/ffi/package.blood).
The [sample](../tests/ffi/main.blood)
passes two byte slices to [C](../tests/ffi/reverse.c) as pointer and length
pairs. With the same optional dependencies installed, try the following.

```sh
python -m ziglang cc -target x86-freestanding -mcpu=i386 -Os -fno-stack-protector -c tests/ffi/reverse.c -o reverse.o
blood386 run tests/ffi --object reverse.o
blood386 build tests/ffi --object reverse.o -o PROBE.EXE
```

The output is `Dos386`. Use the 32-bit C calling convention and check
record layouts before sharing structs. The linker supplies no system libc,
dynamic loader or OS sockets. The [build script](../tools/build_net.py)
links only the needed C functions and replaces 486 byte swaps before
assembly. This client exposes a small [Blood interface](../native/main.blood)
specific to its single connection. General Blood socket services remain
unavailable.

## Implementation and sources

The [networking design](https://avwohl.github.io/freedos_micro_python/networking-internals.html)
and [NE2000 reference](https://github.com/avwohl/freedos_micro_python/blob/dc07dd7f7f95dac079b82e56232bfaa311aa8f22/src/freedos_micro_python/port/pktdrv_uc386dos.c)
come from the FreeDOS MicroPython port. See its [MIT notice](licenses/MicroPythonPort.txt).
The [packet driver receiver](../native/packet.asm) queues frames in
conventional memory. Only the [foreground loop](../native/stack.c) calls lwIP and DOS.
The client uses libssh2's nonblocking callbacks over lwIP, Mbed TLS
for HTTPS and SSH cryptography, and the same [HTTP parser](../tests/transfer/http.blood)
and [SFTP v3 packets](../tests/transfer/sftp.blood) as the relay suite.

[Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28)
adds AWS-LC backends for cryptography and TLS. Its prebuilt archives
cover 64-bit targets only. The DOS client needs i386 code, and SSH
still requires session negotiation, authentication and channels.
The client uses libssh2 for those operations and sends the Blood
SFTP packets through an SSH subsystem channel.

The separate native build fetches [lwIP 2.2.1](https://github.com/lwip-tcpip/lwip/blob/STABLE-2_2_1_RELEASE/COPYING),
[libssh2 1.11.1](https://github.com/libssh2/libssh2/blob/libssh2-1.11.1/COPYING)
and [Mbed TLS 3.6.8](https://github.com/Mbed-TLS/mbedtls/blob/v3.6.8/LICENSE).
Their source trees and license files stay in the build directory.
See also the [runtime notices](port.md#distribution).
