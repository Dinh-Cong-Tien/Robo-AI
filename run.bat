@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Dang tao moi truong ao va cai thu vien, vui long doi...
    py -3.12 -m venv .venv || python -m venv .venv
    .venv\Scripts\python -m pip install --upgrade pip
    .venv\Scripts\python -m pip install -r smart_trainer\requirements.txt
)
.venv\Scripts\python smart_trainer\main.py %*
pause
