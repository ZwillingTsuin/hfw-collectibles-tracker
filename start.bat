@echo off
rem Starts the local server with Python 3.9 or newer. That is all this file does; you can read server.py first.
pushd "%~dp0"
set "PY="
rem Ask each candidate for its version: the Microsoft Store placeholder "python" fails this and is skipped.
py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul && set "PY=py -3"
if defined PY goto run
python -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul && set "PY=python"
if defined PY goto run
echo Python 3.9 or newer was not found.
echo Install it from https://www.python.org/downloads/ and start this file again.
pause
popd
exit /b 1
:run
%PY% server.py %*
if errorlevel 1 pause
popd
