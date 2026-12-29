# Build and check a release

Use a clean source tree and the [host requirements](install.md#install-the-compiler-on-a-modern-computer).
Activate a fresh Python environment, then run

```sh
python -m pip install -e ".[media,test]"
python tools/release.py --iso
```

The script builds a source archive and Python wheel, compiles all seven
examples, and writes `dist/release`. Use `--out DIR` to select a fresh
output directory. Omit `--iso` for a ZIP-only DOS release. Upload only
the files named in the new `SHA256SUMS` and the checksum file itself.

* `BLOOD386.ZIP` follows the [FreeDOS package format](https://help.freedos.org/docs/info/package.html).
  It includes the LSM, DOS executables, text instructions, license notices
  and the complete host source distribution renamed to `B386.TGZ`.
* `B386REPO.ZIP` wraps the package with a `DEVEL\INDEX.LST` containing
  its CRC32 and a `PKG_INFO` directory containing metadata and a file
  list. These let FDIMPLES discover the add-on independently. FDNPKG
  reads the same index compressed as `DEVEL\INDEX.GZ`.
* `BLOOD386.ISO` carries the same repository as a level 1 ISO 9660 data CD.

## Verify

Set `BLOOD386_RELEASE` to the absolute path of `dist/release` after an ISO
build. Run `python -m pytest -q -rs` and check the skip summary. See
[the test setup](port.md#build-and-test) for the compiler and boot tests.

For the installer tests, point `FDNPKG_ZIP` at the unmodified FreeDOS 1.4
[FDNPKG archive](https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.4/net/fdnpkg.zip).
The [CI workflow](../.github/workflows/test.yml) pins the download by SHA-256,
tests the ZIP and FDNPKG lookup in DOSBox, and boots FreeDOS under QEMU with a
second blank floppy for the installed programs.

To test both menu paths, also point `FDIMPLES_ZIP` at
[FDIMPLES](https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.4/apps/fdimples.zip)
and `DOSBOX` at DOSBox Staging with `AUTOTYPE` support. Run
`python -m pytest -q -rs tests/test_media.py`. The tests select the package
from the mounted ISO and the extracted repository, check program output
and remove the package. Neither installer is redistributed.

Before tagging, install the wheel in a clean environment outside the source
tree and build `blood new demo` with `blood386 build demo -o DEMO.EXE`.
Keep the version in `pyproject.toml` and download links in sync. Check the
upstream license files again when updating Blood or the extender.
