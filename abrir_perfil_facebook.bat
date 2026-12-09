@echo off
rem Abre el perfil de Facebook de Login Project en todos los telefonos conectados.
cd /d "%~dp0"
rem Usa el entorno de Python de este PC (lo crea iniciar.bat) y el adb de tools\scrcpy.
set "PY=.venv-local-%COMPUTERNAME%\Scripts\python.exe"
if not exist "%PY%" (
    echo Abre primero Login Control con iniciar.bat: prepara el entorno de Python de este PC.
    pause
    exit /b 1
)
if exist "tools\scrcpy\adb.exe" set "PATH=%CD%\tools\scrcpy;%PATH%"
"%PY%" abrir_enlace.py "https://www.facebook.com/share/1GAYBYZMdy/?mibextid=wwXIfr" com.facebook.katana "Login Project"
pause
