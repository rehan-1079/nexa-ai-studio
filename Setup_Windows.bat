@echo off
cd /d "%~dp0"
py -3 -m venv .venv || goto :fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :fail
where ollama >nul 2>nul || goto :ollama
ollama pull gemma3:4b || goto :fail
echo Setup complete. Double-click Start_Nexa.bat.
pause
exit /b 0
:ollama
echo Install Ollama from https://ollama.com/download/windows then reopen this script.
:fail
echo Setup is incomplete. Review the message above.
pause
exit /b 1
