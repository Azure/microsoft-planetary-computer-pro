@echo off
rem Starts the Washington energy demo app and opens it in the browser. Close this window (or press Ctrl+C) to stop it.
cd /d "%~dp0"
start "" http://localhost:8001
".venv\Scripts\python.exe" app\server.py
