@echo off
title Game Copilot
cd /d "%~dp0"
py -3 -c "import sys;assert sys.version_info >= (3,11) and sys.maxsize > 2**32" 2>nul
if errorlevel 1 (
 echo Install Windows Python 3.11 or later x64 with the py launcher.
 pause
 exit /b 1
)
tasklist /FI "IMAGENAME eq FRCS.exe" | findstr /I "FRCS.exe" >nul
if errorlevel 1 start "" "%~dp0FRCS.exe"
echo Wait for moving FRCS preview. Use offline or private practice.
choice /c UDS /m "Jump binding: U wheel up, D wheel down, S space"
set "jump=up"
if errorlevel 2 set "jump=down"
if errorlevel 3 set "jump=space"
choice /c LC /m "L local only, C cloud vision (paid OpenAI API)"
if errorlevel 2 (
 py -3 game_copilot.py --jump %jump% --cloud
) else (
 py -3 game_copilot.py --jump %jump%
)
pause
