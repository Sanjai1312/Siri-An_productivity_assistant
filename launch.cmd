@echo off
cd /d "%~dp0"
if not exist "%LOCALAPPDATA%\NOVA\venv\Scripts\pythonw.exe" (
 echo Run powershell -ExecutionPolicy Bypass -File .\setup.ps1 first
 pause
 exit /b 1
)
start "" "%LOCALAPPDATA%\NOVA\venv\Scripts\pythonw.exe" "%~dp0main.py"
