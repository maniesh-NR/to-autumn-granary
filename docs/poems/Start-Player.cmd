@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 serve.py 0 --open
    goto :done
)
where python >nul 2>nul
if not errorlevel 1 (
    python serve.py 0 --open
    goto :done
)
echo Python 3 is required to start the local player.
:done
if errorlevel 1 pause
