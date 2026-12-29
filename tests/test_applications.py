"""Scripted console and Sudoku workloads for the DOS target."""

import shutil
import subprocess
from urllib.parse import quote

import pytest
from uc386 import dos_emu


def emulate(application, name, mode, text, *, files=None, status=0):
    raw = application(name).raw
    result = dos_emu.run(
        raw,
        stdin_bytes=text.encode("ascii"),
        argv=[name, mode],
        vfiles_init=files,
        fs_mode="strict83",
    )
    assert not result.error and not result.timed_out, result
    assert result.exit_code == status, result
    return result


def dungeon_frame(row1, row2):
    return f"#######\n{row1}\n{row2}\n#.....#\n#######\n"


MOVES = "wddsdddw"
ESCAPE = (
    dungeon_frame("#@.#.>#", "#..k..#")
    + "wall\n"
    + dungeon_frame("#.@#.>#", "#..k..#")
    + "wall\n"
    + dungeon_frame("#..#.>#", "#.@k..#")
    + "key\n"
    + dungeon_frame("#..#.>#", "#..@..#")
    + dungeon_frame("#..#.>#", "#...@.#")
    + dungeon_frame("#..#.>#", "#....@#")
    + dungeon_frame("#..#.@#", "#.....#")
    + "escaped\n"
)


def warehouse_frame(middle, top="#.....#", bottom="#..+..#"):
    return f"#######\n{top}\n{middle}\n{bottom}\n#######\n"


PUSHES = "dddzwds"
DELIVERY = (
    warehouse_frame("#@O..##")
    + "push\n"
    + warehouse_frame("#.@O.##")
    + "push\n"
    + warehouse_frame("#..@O##")
    + "blocked\nundo\n"
    + warehouse_frame("#.@O.##")
    + warehouse_frame("#..O.##", "#.@...#")
    + warehouse_frame("#..O.##", "#..@..#")
    + "push\n"
    + warehouse_frame("#..@.##", bottom="#..*..#")
    + "delivered\n"
)

QUAY = "Quay. Stairs east.\n"
LOFT = "Loft. Quay west, beacon north.\n"
SAVE = "look\ninventory\neast\nnorth\ntake lens\ninventory\nsave\nwest\nquit\n"
SAVED = QUAY + "Empty.\n" + LOFT + "Need a lens.\nTaken.\nBrass lens.\nSaved.\n" + QUAY
LOAD = "look\ninventory\nrestore\ninventory\nnorth\nquit\n"
RESTORED = QUAY + "Empty.\n" + LOFT + "Brass lens.\nBeacon. The bay glows.\n"


def test_rogue(application):
    assert emulate(application, "console", "rogue", MOVES).stdout == ESCAPE
    # Take the lower corridor past the key. The same exit must stay locked.
    stopped = emulate(application, "console", "rogue", "ssddddwwq", status=1)
    assert stopped.stdout.endswith(dungeon_frame("#..#.>#", "#..k.@#") + "locked\n")


def test_rogue_keyboard(application, dosbox, tmp_path):
    """Feed the BIOS keyboard queue and leave DOS stdin attached to CON."""
    shutil.copy(application("console").exe, tmp_path)
    source = tmp_path / "KEYS.ASM"
    source.write_text(
        f"""bits 16
org 100h
    mov si, keys
next:
    lodsb
    test al, al
    jz done
    mov cl, al
    xor ch, ch
    mov ah, 05h
    int 16h
    test al, al
    jz next
    mov ax, 4c01h
    int 21h
done:
    mov ax, 4c00h
    int 21h
keys db "{MOVES}", 13, 0
""",
        encoding="ascii",
    )
    subprocess.run(["nasm", "-f", "bin", source, "-o", tmp_path / "KEYS.COM"], check=True)
    (tmp_path / "RUN.BAT").write_bytes(
        b"@echo off\r\nset DOS32A=/NOWARN:9004\r\nKEYS.COM\r\nif errorlevel 1 goto fail\r\n"
        b"console rogue > KEYS.OUT\r\nif errorlevel 1 goto fail\r\necho pass > PASS.TXT\r\n"
        b":fail\r\nexit\r\n"
    )
    files = dosbox(tmp_path)
    assert "PASS.TXT" in files
    assert files["KEYS.OUT"].read_bytes() == dos_text(ESCAPE)


def test_sokoban(application):
    assert emulate(application, "console", "sokoban", PUSHES).stdout == DELIVERY
    stopped = emulate(application, "console", "sokoban", "daz", status=1)
    assert stopped.stdout.endswith("undo\n" + warehouse_frame("#.@O.##"))


def test_advent(application):
    first = emulate(application, "console", "advent", SAVE)
    assert first.stdout == SAVED
    assert first.vfiles[b"C:\\BEACON.SAV"] == b"\x01\x01"
    second = emulate(application, "console", "advent", LOAD, files=first.vfiles)
    assert second.stdout == RESTORED
    emulate(
        application, "console", "advent", "restore\n", files={b"C:\\BEACON.SAV": b"\xff"}, status=2
    )


PUZZLE = "530070000600195000098000060800060003400803001700020006060000280000419005000080079"
SOLUTION = "534678912672195348198342567859761423426853791713924856961537284287419635345286179"
DOTS = PUZZLE.replace("0", ".")
GRID = "\n".join(DOTS[i : i + 9] for i in range(0, 81, 9))
QUERY = "?puzzle=" + quote(GRID.replace("\n", "\r\n"))


@pytest.mark.parametrize(
    "puzzle,solution",
    [
        (PUZZLE, SOLUTION),
        (
            "003020600900305001001806400008102900700000008006708200002609500800203009005010300",
            "483921657967345821251876493548132976729564138136798245372689514814253769695417382",
        ),
        (SOLUTION, SOLUTION),
    ],
)
def test_sudoku_solve(application, puzzle, solution):
    assert emulate(application, "sudoku", "solve", puzzle).stdout == solution + "\n"


@pytest.mark.parametrize(
    "mode,expected", [("dots", DOTS), ("zeros", PUZZLE), ("grid", GRID), ("url", QUERY)]
)
def test_sudoku_roundtrip(application, mode, expected):
    spaced = "\r\n".join(" ".join(row) for row in GRID.splitlines())
    output = emulate(application, "sudoku", mode, spaced).stdout
    assert output == expected + "\n"
    assert emulate(application, "sudoku", "zeros", output).stdout == PUZZLE + "\n"


@pytest.mark.parametrize(
    "text",
    [
        "",
        PUZZLE[:-1],
        PUZZLE + "0",
        "X" + PUZZLE[1:],
        "1.......1".ljust(81, "."),  # row only
        ("1" + "." * 71 + "1").ljust(81, "."),  # column only
        "1.........1".ljust(81, "."),  # box only
        GRID.replace("\n", "", 1),
        "?puzzle=%zz",
        "?puzzle=%ff",
        QUERY + "%",
    ],
)
def test_sudoku_invalid(application, text):
    result = emulate(application, "sudoku", "solve", text, status=2)
    assert result.stderr == "invalid puzzle\n" and not result.stdout


def test_sudoku_impossible(application):
    # A locally legal 1 in the third cell makes the puzzle unsatisfiable.
    result = emulate(application, "sudoku", "solve", PUZZLE[:2] + "1" + PUZZLE[3:], status=3)
    assert result.stderr == "no solution\n" and not result.stdout


def dos_text(text):
    return text.replace("\n", "\r\n").encode("ascii")


def prepare_batch(application, tmp_path, finish):
    for name in ("console", "sudoku"):
        shutil.copy(application(name).exe, tmp_path)
    batch = ["@echo off", "set DOS32A=/NOWARN:9004"]
    cases = [
        ("console rogue", MOVES, ESCAPE),
        ("console sokoban", PUSHES, DELIVERY),
        ("console advent", SAVE, SAVED),
        ("console advent", LOAD, RESTORED),
        ("sudoku url", GRID, QUERY + "\n"),
        ("sudoku solve", QUERY, SOLUTION + "\n"),
    ]
    for i, (command, data, _) in enumerate(cases):
        (tmp_path / f"{i}.IN").write_bytes(dos_text(data))
        batch += [f"{command} < {i}.IN > {i}.OUT", "if errorlevel 1 goto failed"]
    batch += ["echo success > PASS.TXT", ":failed", finish]
    (tmp_path / "RUN.BAT").write_bytes(dos_text("\n".join(batch) + "\n"))
    return {f"{i}.OUT": dos_text(expected) for i, (_, _, expected) in enumerate(cases)} | {
        "BEACON.SAV": b"\x01\x01"
    }


def test_applications_dosbox(application, dosbox, tmp_path):
    expected = prepare_batch(application, tmp_path, "exit")
    files = dosbox(tmp_path)
    assert "PASS.TXT" in files
    for name, data in expected.items():
        assert files[name].read_bytes() == data


def test_applications_freedos(application, freedos, tmp_path):
    expected = prepare_batch(application, tmp_path, "DONE.COM")
    freedos(["CONSOLE.EXE", "SUDOKU.EXE", *tmp_path.glob("*.IN")], expected)
