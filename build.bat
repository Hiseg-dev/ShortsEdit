@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente .venv com pillow e yt-dlp...
    uv venv .venv
    uv pip install --python .venv\Scripts\python.exe -r requirements.txt
)
".venv\Scripts\python.exe" -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
    echo Instalando PyInstaller...
    uv pip install --python .venv\Scripts\python.exe pyinstaller
    if errorlevel 1 (
        echo Falha ao instalar PyInstaller. Instale o uv ou rode: pip install pyinstaller
        pause
        exit /b 1
    )
)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean ShortsEdit.spec
if errorlevel 1 (
    echo Build falhou.
    pause
    exit /b 1
)
echo Build pronto: dist\ShortsEdit.exe
pause
