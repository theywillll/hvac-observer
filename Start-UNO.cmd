@echo off
setlocal
cd /d "%~dp0"
python -m scripts.uno_room
if errorlevel 1 pause
