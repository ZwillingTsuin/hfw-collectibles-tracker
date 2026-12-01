@echo off
rem Starts the local server with Python. That is all this file does; you can read server.py first.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 server.py %* & goto done)
where python >nul 2>nul && (python server.py %* & goto done)
echo Python 3 was not found. Install it from https://www.python.org/downloads/ and start this file again.
pause
exit /b 1
:done
if errorlevel 1 pause
