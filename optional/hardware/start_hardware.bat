@echo off
setlocal
cd /d "%~dp0..\.."
title Wildlife Sentinel Optional Hardware
if not exist ".venv\Scripts\python.exe" (
  echo Run start.bat --setup first to prepare the Python environment.
  exit /b 1
)
".venv\Scripts\python.exe" optional\hardware\hardware_listener.py %*
exit /b %errorlevel%
