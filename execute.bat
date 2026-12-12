@echo off
setlocal EnableExtensions DisableDelayedExpansion
title FlowNotes

for /f %%A in ('echo prompt $E ^| cmd /d') do set "ESC=%%A"
if defined ESC (
    set "CYAN=%ESC%[96m"
    set "YELLOW=%ESC%[93m"
    set "RED=%ESC%[91m"
    set "RESET=%ESC%[0m"
)

echo %CYAN%========================================%RESET%
echo %CYAN%               FlowNotes                %RESET%
echo %CYAN%========================================%RESET%
echo.

echo %YELLOW%[PASO 1/5] Ubicando el directorio del proyecto...%RESET%
pushd "%~dp0" || (
    echo %RED%[ERROR] No se pudo abrir el directorio del proyecto.%RESET%
    pause
    exit /b 1
)
if not exist "main.py" (
    set "ERROR_MESSAGE=No se encontro main.py junto a execute.bat."
    goto :error
)

echo %YELLOW%[PASO 2/5] Detectando Python...%RESET%
set "VENV_PYTHON=.venv\Scripts\python.exe"
if exist "%VENV_PYTHON%" (
    "%VENV_PYTHON%" -c "import sys; sys.exit(sys.version_info.major != 3)" >nul 2>&1
    if not errorlevel 1 goto :venv
    set "ERROR_MESSAGE=El Python de .venv no funciona. Renombra .venv y vuelve a ejecutar este archivo."
    goto :error
)

set "BASE_PYTHON="
py -3 -c "import venv" >nul 2>&1
if not errorlevel 1 set "BASE_PYTHON=py -3"
if not defined BASE_PYTHON (
    python -c "import venv" >nul 2>&1
    if not errorlevel 1 set "BASE_PYTHON=python"
)
if not defined BASE_PYTHON (
    set "ERROR_MESSAGE=No se encontro Python 3 con venv. Instala Python y vuelve a intentar."
    goto :error
)

:venv
echo %YELLOW%[PASO 3/5] Preparando el entorno virtual...%RESET%
if not exist "%VENV_PYTHON%" (
    %BASE_PYTHON% -m venv ".venv"
    if errorlevel 1 (
        set "ERROR_MESSAGE=No se pudo crear el entorno virtual."
        goto :error
    )
)

echo %YELLOW%[PASO 4/5] Verificando dependencias...%RESET%
if exist "requirements.txt" (
    "%VENV_PYTHON%" -m pip install -r "requirements.txt"
    if errorlevel 1 (
        set "ERROR_MESSAGE=No se pudieron instalar las dependencias."
        goto :error
    )
) else (
    echo [INFO] No se encontro requirements.txt. Se omite la instalacion.
)

set "APP_URL=http://127.0.0.1:8080"
echo %YELLOW%[PASO 5/5] Iniciando FlowNotes en %APP_URL%...%RESET%
echo [INFO] Presiona Ctrl+C para detener la app.
start "" /b powershell.exe -NoProfile -Command "$url = '%APP_URL%'; for ($attempt = 0; $attempt -lt 30; $attempt++) { try { Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 1 -ErrorAction Stop | Out-Null } catch { Start-Sleep -Seconds 1; continue }; Start-Process $url; break }"
"%VENV_PYTHON%" main.py
if errorlevel 1 (
    set "ERROR_MESSAGE=FlowNotes termino con errores."
    goto :error
)
popd
exit /b 0

:error
echo %RED%[ERROR] %ERROR_MESSAGE%%RESET%
popd
pause
exit /b 1
