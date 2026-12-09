@echo off
setlocal
echo Login Control - Arranque con Python local
cd /d "%~dp0"
if errorlevel 1 goto :error
if not exist "app.py" goto :missing_files
if not exist "requirements.txt" goto :missing_files

rem Usar adb, scrcpy y gnirehtet que viajan en la carpeta tools, sin instalar nada aparte.
if exist "%CD%\tools\scrcpy\adb.exe" set "PATH=%CD%\tools\scrcpy;%PATH%"
if not exist "tools\gnirehtet\gnirehtet-rust-win64\gnirehtet.exe" echo Aviso: falta tools\gnirehtet. Internet por USB no funcionara.

rem Look for an environment for this PC and skip any unusable copied copies.
set "BASE_ENV=.venv-local-%COMPUTERNAME%"
set "ENV_DIR=%BASE_ENV%"
set "ENV_NUMBER=0"
:find_environment
if exist "%ENV_DIR%\Scripts\python.exe" (
    "%ENV_DIR%\Scripts\python.exe" -c "import sys, tkinter; assert sys.version_info >= (3, 10)" >nul 2>&1
    if not errorlevel 1 goto :dependencies
)
if not exist "%ENV_DIR%" goto :find_python
set /a ENV_NUMBER+=1
set "ENV_DIR=%BASE_ENV%-%ENV_NUMBER%"
goto :find_environment

:find_python
py -3 -c "import sys, tkinter; assert sys.version_info >= (3, 10)" >nul 2>&1
if not errorlevel 1 (
    echo Preparando el entorno de Python para este PC...
    py -3 -m venv "%ENV_DIR%"
    if errorlevel 1 goto :error
    goto :dependencies
)
python -c "import sys, tkinter; assert sys.version_info >= (3, 10)" >nul 2>&1
if errorlevel 1 goto :missing_python
echo Preparando el entorno de Python para este PC...
python -m venv "%ENV_DIR%"
if errorlevel 1 goto :error

:dependencies
if not exist "%ENV_DIR%\Scripts\python.exe" goto :error
fc /b "requirements.txt" "%ENV_DIR%\login-control-requirements.txt" >nul 2>&1
if errorlevel 1 (
    echo Instalando las dependencias de Login Control...
    rem Primero desde tools\paquetes (sin internet); si falta algo para esta version de Python, desde internet.
    "%ENV_DIR%\Scripts\python.exe" -m pip install --disable-pip-version-check --no-index --find-links "tools\paquetes" -r "requirements.txt"
    if errorlevel 1 (
        echo Algunas dependencias no estan en tools\paquetes para esta version de Python. Descargando de internet...
        "%ENV_DIR%\Scripts\python.exe" -m pip install --disable-pip-version-check --find-links "tools\paquetes" -r "requirements.txt"
        if errorlevel 1 goto :error
    )
    copy /y "requirements.txt" "%ENV_DIR%\login-control-requirements.txt" >nul
    if errorlevel 1 goto :error
)
echo Abriendo Login Control...
"%ENV_DIR%\Scripts\python.exe" -B "%CD%\app.py"
if errorlevel 1 goto :app_error
exit /b 0

:app_error
echo Login Control se cerro con un error. Copia el mensaje que aparece arriba.
pause
exit /b 1

:missing_python
echo Instala Python 3.10 o superior con Tcl/Tk desde python.org.
echo Marca Add Python to PATH, o instala el lanzador py, y abre iniciar.bat de nuevo.
pause
exit /b 1

:missing_files
echo Copia la carpeta completa de Login Control, incluidos app.py y requirements.txt.
pause
exit /b 1

:error
echo No se pudo iniciar Login Control. Revisa el error anterior.
echo La primera preparacion necesita Internet para instalar las dependencias.
pause
exit /b 1
