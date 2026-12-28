@echo off
setlocal
rem Optional checkout-local toolchain, with normal PATH as a fallback.
set "PATH=%~dp0.tools\bin;%~dp0.tools\nasm-2.16.03;%~dp0.venv\Scripts;%PATH%"
set "PYTHONPATH=%~dp0src;%PYTHONPATH%"
python -m blood386 %*
exit /b %ERRORLEVEL%
