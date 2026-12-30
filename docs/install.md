# Install Blood386

Use [Blood386 0.1.0a3](https://github.com/avwohl/blood386/releases/tag/v0.1.0a3) for the FreeDOS compiler. Both
kits include `BLOOD.EXE`, [`COMPILER.TXT`](compiler.txt) and
[seven editable `.BLD` files](programs.md#installed-examples).
Use a 386 or later with at least 8 MiB of RAM and a writable directory.
The older 0.1.0a2 packages predate the DOS compiler.

## Compile on FreeDOS

* **Portable kit** — Extract [BLOODDOS.ZIP](https://github.com/avwohl/blood386/releases/download/v0.1.0a3/BLOODDOS.ZIP)
  with its subdirectories intact,
  for example to `C:\BLOOD`. At the FreeDOS prompt, switch to `C:` and
  run `CD \BLOOD`.
* **Full package** — [Install BLOOD386.ZIP](#install-the-package-directly) or
  [use FDIMPLES](#install-with-fdimples). Switch to `C:` and run
  `CD \DEVEL\BLOOD386` for the default installation.

In either directory, compile and run the [hello example](../examples/hello/main.blood).

```bat
COPY EXAMPLES\HELLO.BLD DEMO.BLD
BLOOD DEMO.BLD
DEMO.EXE
```

You should see `Hello from Blood on a 386!`. Use `EDIT DEMO.BLD` to
change the greeting. Save and exit, then run `BLOOD DEMO.BLD` and
`DEMO.EXE` again. Only the EXE is needed to run the compiled program.

Use `-o` to choose the output filename. The [division example](../examples/divide/main.blood)
prints `3 remainder 2`.

```bat
BLOOD EXAMPLES\DIVIDE.BLD -o CALC.EXE
CALC 17 5
```

See [Compile your own program](../README.md#compile-your-own-program) for a complete
source file you can type into the FreeDOS editor, or
[build the other examples](programs.md#installed-examples).

## Install the package directly

Download [BLOOD386.ZIP](https://github.com/avwohl/blood386/releases/download/v0.1.0a3/BLOOD386.ZIP).
Allow 16 MiB of RAM for the [included tests](programs.md#dos-test-programs). At the FreeDOS prompt,
change to the directory containing `BLOOD386.ZIP`. Keep its filename
intact and leave the package compressed.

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

* **CD** — Mount [BLOOD386.ISO](https://github.com/avwohl/blood386/releases/download/v0.1.0a3/BLOOD386.ISO)
  in your VM's CD drive or burn it as a disc image.
  With the disc at `D:`, run `FDIMPLES D:\PACKAGES`.
* **Directory** — Extract [B386REPO.ZIP](https://github.com/avwohl/blood386/releases/download/v0.1.0a3/B386REPO.ZIP)
  to `C:\B386`, preserving the folders.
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
URL is unverified. The [installer tests](../tests/test_media.py) use locally mounted media.

## Run the examples and tests

With the default FreeDOS 1.4 `dir devel` setting, try the prebuilt
[HELLO](../examples/hello/main.blood), [ARGS](../examples/args/main.blood)
and [WC](../examples/wc/main.blood) programs.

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

Run the [offline tests](../tests/replay/RUNTESTS.BAT) on a writable drive.

```bat
C:
CD \DEVEL\BLOOD386\TESTS
RUNTESTS
```

Look for `Offline tests passed.` The batch file stops if `BEACON.SAV` or
`COPY.BIN` already exists. See [`TESTS.TXT`](dos-tests.txt) on the CD or `README.TXT` in
the installed `TESTS` directory for [individual commands](programs.md#dos-test-programs).
[Network tests](network.md) require separate setup. Installation and
`RUNTESTS` never initiate network connections.

## Remove the package

Leave the program directory and run `FDINST REMOVE BLOOD386`. Files that
the programs created, including `DEMO.TXT` from [`FILES`](../examples/files/main.blood), can remain.
