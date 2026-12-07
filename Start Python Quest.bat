@echo off
title Python Quest
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo First-time setup: creating the environment and installing packages...
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

echo Starting Python Quest... your browser will open shortly.
echo Close this window (or press Ctrl+C) to stop the app.
".venv\Scripts\python.exe" -m streamlit run app.py
pause
