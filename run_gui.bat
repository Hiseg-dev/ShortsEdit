@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente .venv com pillow e yt-dlp...
    uv venv .venv
    uv pip install --python .venv\Scripts\python.exe pillow yt-dlp
)
".venv\Scripts\python.exe" -m shortsedit.gui
if errorlevel 1 pause
