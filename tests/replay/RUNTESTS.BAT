@echo off
if exist BEACON.SAV goto busy
if exist COPY.BIN goto busy
echo Rogue
CONSOLE rogue < ROGUE.IN
if errorlevel 1 goto failed
echo Sokoban
CONSOLE sokoban < SOKOBAN.IN
if errorlevel 1 goto failed
echo Advent
CONSOLE advent < ADVENT.IN
if errorlevel 1 goto failed
CONSOLE advent < RESTORE.IN
if errorlevel 1 goto failed
del BEACON.SAV
echo Sudoku
SUDOKU solve < SUDOKU.IN
if errorlevel 1 goto failed
echo Streams
STREAMS < SUDOKU.IN
if errorlevel 1 goto failed
del COPY.BIN
echo C interop
PROBE
if errorlevel 1 goto failed
echo.
TRAP ok
if errorlevel 1 goto failed
echo Offline tests passed.
goto done
:busy
echo Move BEACON.SAV and COPY.BIN out of this directory and try again.
goto done
:failed
echo Test failed. Run from the installed TESTS directory.
:done
