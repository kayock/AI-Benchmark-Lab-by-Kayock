@echo off
cd /d "%~dp0"
if not defined LAB_PORT set LAB_PORT=8765
.venv\Scripts\python.exe -m uvicorn lab.app:app --host 127.0.0.1 --port %LAB_PORT%
