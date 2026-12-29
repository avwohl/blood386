# Install Blood386

For the examples and DOS tests, use the **0.1.0a2** files in `dist/release`
from a [current build](release.md). Choose one installation method below.
Install the host compiler separately to build or change programs.

The links in this table point to the [earlier 0.1.0a1 release](https://github.com/avwohl/blood386/releases/tag/v0.1.0a1).
Its installer includes only the seven examples and has no `TESTS` directory.

| Download | Use it for |
| --- | --- |
| [BLOOD386.ZIP](https://github.com/avwohl/blood386/releases/download/v0.1.0a1/BLOOD386.ZIP) | One local FreeDOS package for FDINST or FDNPKG |
| [B386REPO.ZIP](https://github.com/avwohl/blood386/releases/download/v0.1.0a1/B386REPO.ZIP) | An FDIMPLES repository on a hard disk or USB drive |
| [BLOOD386.ISO](https://github.com/avwohl/blood386/releases/download/v0.1.0a1/BLOOD386.ISO) | The same repository on a nonbootable ISO 9660 data CD |
| [Python wheel](https://github.com/avwohl/blood386/releases/download/v0.1.0a1/blood386-0.1.0a1-py3-none-any.whl) | Install the host compiler |
| [Source archive](https://github.com/avwohl/blood386/releases/download/v0.1.0a1/blood386-0.1.0a1.tar.gz) | Build from source with examples, tests and documentation |

Use `SHA256SUMS` from the same build as the ZIP or ISO.
The [0.1.0a1 checksums](https://github.com/avwohl/blood386/releases/download/v0.1.0a1/SHA256SUMS) apply only to the downloads above.
Use `Get-FileHash BLOOD386.ISO` in PowerShell or `sha256sum BLOOD386.ISO` on Linux,
substituting the name of the file you downloaded.

## Install the package directly

Use a 386 or later with extended memory. Allow at least 8 MiB of RAM for
the examples and 16 MiB for the tests. At the FreeDOS prompt, change to the directory containing
`BLOOD386.ZIP`. Keep its filename intact and leave the package compressed.

```bat
FDINST INSTALL BLOOD386.ZIP
```

You can also use `FDNPKG INSTALL BLOOD386.ZIP`. On a system without a package
manager, unzip into an empty directory and run `DEVEL\BLOOD386\HELLO.EXE`
from there. Manual extraction bypasses package tracking.

## Install with FDIMPLES

This add-on supplies its own package list. No changes to the FreeDOS
repositories or startup files are needed. FDIMPLES uses FDINST to perform
the installation. Both should be on your PATH, with `DOSDIR` and `TEMP` set.

* **CD** — Mount the ISO in your VM's CD drive or burn it as a disc image.
  With the disc at `D:`, run `FDIMPLES D:\PACKAGES`.
* **Directory** — Extract `B386REPO.ZIP` to `C:\B386`, preserving the folders.
  Run `FDIMPLES C:\B386\PACKAGES`. Leave the inner `BLOOD386.ZIP` intact.

Select **Development**, press **Tab** to reach the packages, and press
**Space** on **BLOOD386**. Tab to **OK** and press **Enter**. If only installed
packages appear, check that the path passed to FDIMPLES contains both
`DEVEL\INDEX.LST` and `PKG_INFO\BLOOD386.LSM`. The
[FreeDOS guide](https://www.freedos.org/books/get-started/10-using-fdimples/)
illustrates the menu. The [command reference](https://help.fdos.org/en/hhstndrd/base/fdimples.htm)
covers local repository paths.

### Use FDNPKG with the add-on index

For a temporary local repository, copy `%DOSDIR%\BIN\FDNPKG.CFG` to a new
file such as `C:\B386.CFG`. Keep its directory mappings and replace the
`REPO` lines in the copy with just `REPO D:\PACKAGES\DEVEL` for the CD
or `REPO C:\B386\PACKAGES\DEVEL` for the extracted repository.
In a session with no existing `FDNPKG.CFG` override, run

```bat
SET FDNPKG.CFG=C:\B386.CFG
FDNPKG INSTALL BLOOD386
SET FDNPKG.CFG=
```

This looks up the package by name. For a single install, using the ZIP
directly is simpler.

### Network CD drives

The [mTCP NetCD announcement](https://sourceforge.net/p/freedos/mailman/message/59443899/)
describes ISO support in NetDrive. The author used a
[NetDrive server](https://sourceforge.net/p/freedos/mailman/message/59449500/).
Download the ISO over HTTPS on the host first. If you use NetDrive, make the
image available through its server, mount it with your CD driver, then use
the drive letter shown in DOS. Direct mounting from a GitHub HTTP or HTTPS
URL is unverified. The release tests use locally mounted media.

## Run the examples and tests

With the default FreeDOS 1.4 `dir devel` setting, try

```bat
C:
CD \DEVEL\BLOOD386
HELLO
ARGS hello "two words"
WC < README.TXT
```

`HELLO` prints `Hello from Blood on a 386!`. If the directory differs, check
`%DOSDIR%\PACKAGES\BLOOD386.LST` for installed paths. The documentation and
licenses normally go in `%DOSDIR%\DOC\BLOOD386`. The package ZIP also holds
the full host source archive at `SOURCE\BLOOD386\B386.TGZ`. FreeDOS normally
skips source files on installation.

With the 0.1.0a2 installer, try the offline tests on a writable drive.

```bat
C:
CD \DEVEL\BLOOD386\TESTS
RUNTESTS
```

Look for `Offline tests passed.` The batch file stops if `BEACON.SAV` or
`COPY.BIN` already exists. See `TESTS.TXT` on the CD or `README.TXT` in
the installed `TESTS` directory for [individual commands](programs.md#dos-test-programs).
[Network tests](network.md) require separate setup. Installation and
`RUNTESTS` never initiate network connections.

## Remove the package

Leave the program directory and run `FDINST REMOVE BLOOD386`. Files that
the programs created, including `DEMO.TXT` from `FILES`, can remain.

## Install the compiler on a modern computer

1. Install Python 3.11 or later, [NASM](https://www.nasm.us/) and
   [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25)
   for your host. Keep the extracted Blood distribution together, including
   its standard library. Check `blood --version` and `nasm -v`. Blood386
   checks the exact Blood version because the compiler's IR changes.
2. Create a virtual environment with `python -m venv .venv`. Activate it
   with `.venv\Scripts\Activate.ps1` in PowerShell or `. .venv/bin/activate`
   in a POSIX shell.
3. In the download directory, run
   `python -m pip install blood386-0.1.0a2-py3-none-any.whl` for the
   current build. Use the matching filename for older releases. Or unpack the
   source archive and run `python -m pip install .` from its top directory.
   Pip installs the Python dependencies. The wheel includes the assembler
   source used at link time.

Create a new package, edit `demo/main.blood` and build it.

```sh
blood new demo
blood386 build demo -o DEMO.EXE
```

The input directory must contain `package.blood`. Use `--entry demo.main`
to override the default entry point. Copy the EXE to DOS. Each program
includes its runtime and DOS/32A extender. For DOSBox, mount a dedicated
directory containing the EXE as a drive.

For a checkout, `python -m pip install -e ".[run]"` also enables the
[uc386](https://github.com/avwohl/uc386) emulator. Try `blood386 run examples/hello`.
The Windows wrapper `.\blood386.cmd` recognizes `.venv`, `.tools\bin\blood.exe`
and `.tools\nasm-2.16.03` without changing your system PATH.

This product uses DOS/32 Advanced DOS Extender technology.
Read the [distribution notes](port.md#distribution) before sharing executables.
