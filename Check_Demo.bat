@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run Setup_Windows.bat first.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" -m unittest discover -s tests -v || goto :done
".venv\Scripts\python.exe" -m tests.live_model
:done
pause
