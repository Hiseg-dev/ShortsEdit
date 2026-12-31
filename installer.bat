@echo off
cd /d "%~dp0"
if not exist "dist\ShortsEdit.exe" (
    echo Rode build.bat primeiro para gerar dist\ShortsEdit.exe
    pause
    exit /b 1
)
where iscc >nul 2>&1
if errorlevel 1 (
    if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
    if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
)
if not defined ISCC (
    where iscc >nul 2>&1
    if errorlevel 1 (
        echo Instalando Inno Setup via winget...
        winget install --id JRSoftware.InnoSetup -e --silent --accept-package-agreements --accept-source-agreements
        if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
        if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
        if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
    ) else (
        set "ISCC=iscc"
    )
)
if not defined ISCC (
    echo Nao encontrei o ISCC.exe (Inno Setup). Instale o Inno Setup 6 e rode de novo.
    pause
    exit /b 1
)
"%ISCC%" installer.iss
if errorlevel 1 (
    echo Falha ao gerar o instalador.
    pause
    exit /b 1
)
echo Instalador pronto em dist\ShortsEdit_Setup_v0.3.0.exe
pause
