@echo off
cd /d "%~dp0"
if not defined LAB_PORT set LAB_PORT=8765
.venv\Scripts\python.exe -m lab.launcher start
