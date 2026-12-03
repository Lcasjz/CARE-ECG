@echo off
cd /d "%~dp0"
python start_app.py
if errorlevel 1 pause
