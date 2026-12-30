# Build and check a release

These are host instructions for maintainers. To compile your own Blood
program at the DOS prompt, follow [Compile on FreeDOS](install.md#compile-on-freedos).

Use a clean source tree and the [host requirements](host.md#install-the-compiler-on-a-modern-computer).
Activate a fresh Python environment, then run

```sh
python -m pip install -e ".[media,test,network]"
python tools/release.py --iso
```

The [release script](../tools/release.py) builds the [native FreeDOS compiler](compiler.txt), a source
archive and Python wheel, compiles the [seven examples](programs.md#installed-examples)
and seven [test executables](programs.md#dos-test-programs), and
writes `dist/release`. The first build fetches the checksum-pinned
[network libraries](network.md#implementation-and-sources). The network
extra provides Zig's i386 C compiler and linker. Use `--out DIR` to select a fresh
output directory. Omit `--iso` for a ZIP-only DOS release. Upload only
the files named in the new `SHA256SUMS` and the checksum file itself.

* `BLOODDOS.ZIP` is a portable compiler kit. Extract it into a writable
  DOS directory to use `BLOOD.EXE`, `COMPILER.TXT` and the example sources.
* `BLOOD386.ZIP` follows the [FreeDOS package format](https://help.freedos.org/docs/info/package.html).
  It includes the LSM, `BLOOD.EXE`, seven `EXAMPLES\*.BLD` sources,
  [`COMPILER.TXT`](compiler.txt), prebuilt programs, [license notices](port.md#distribution)
  and the complete host source distribution renamed to `B386.TGZ`. The
  `DEVEL\BLOOD386\TESTS` directory includes [`RUNTESTS.BAT`](../tests/replay/RUNTESTS.BAT)
  and [sample inputs](../tests/replay). Test servers, credentials and random seeds stay off the media.
* `B386REPO.ZIP` wraps the package with a `DEVEL\INDEX.LST` containing
  its CRC32 and a `PKG_INFO` directory containing metadata and a file
  list. These let FDIMPLES discover the add-on independently. FDNPKG
  reads the same index compressed as `DEVEL\INDEX.GZ`.
* `BLOOD386.ISO` carries the same repository as a level 1 ISO 9660 data CD.
  Both media have [`TESTS.TXT`](dos-tests.txt) at the root with the installed test guide.

## Verify

Set `BLOOD386_RELEASE` to the absolute path of `dist/release` after an ISO
build. Set `BLOOD386_NETWORK` to the absolute path of `build/native/NETTEST.EXE`
and follow the [network test setup](network.md#build-and-test) for the driver.
Run `python -m pytest -q -rs` and check the skip summary. See
[the test setup](port.md#build-and-test) for the compiler and boot tests.

For the installer tests, point `FDNPKG_ZIP` at the unmodified FreeDOS 1.4
[FDNPKG archive](https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.4/net/fdnpkg.zip).
The [CI workflow](../.github/workflows/test.yml) pins the download by SHA-256,
tests the ZIP and FDNPKG lookup in DOSBox, and boots FreeDOS under QEMU with a
temporary FAT16 hard disk for the ZIP and installed programs. This uses
`mformat`, `mcopy` and `mdir` from mtools.

To test both menu paths, also point `FDIMPLES_ZIP` at
[FDIMPLES](https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.4/apps/fdimples.zip)
and `DOSBOX` at DOSBox Staging with `AUTOTYPE` support. Run
`python -m pytest -q -rs tests/test_media.py`. The [installer tests](../tests/test_media.py)
select the package from the mounted ISO and the extracted repository, run the installed
examples and `RUNTESTS.BAT` and check removal. Neither installer is redistributed.

Before tagging, install the wheel in a clean environment outside the source
tree and build `blood new demo` with `blood386 build demo -o DEMO.EXE`.
Keep the version in `pyproject.toml` and download links in sync. Check the
upstream license files again when updating Blood or the extender.
