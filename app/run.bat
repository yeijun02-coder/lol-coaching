@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 main.py %*
  goto :end
)
where python >nul 2>nul
if %errorlevel%==0 (
  python main.py %*
  goto :end
)
echo [LOL] Python 3 was not found.
echo Install Python 3.10+ from https://www.python.org/downloads/ and check "Add python.exe to PATH".
echo (The official installer includes tkinter, which this app needs.) See README.md for help.
pause
exit /b 1
:end
if errorlevel 1 pause
