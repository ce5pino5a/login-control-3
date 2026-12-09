@echo off
rem Todas las pruebas sin teléfonos con el MISMO Python que usa la ventana (.venv-local-<PC>, como iniciar.bat).
rem 3-12-2026: .venv no tiene uiautomator2; con el de la ventana se prueba lo mismo que se ejecuta.
setlocal
cd /d "%~dp0..\.."
set "PY="
for %%E in (".venv-local-%COMPUTERNAME%" ".venv-local-%COMPUTERNAME%-1" ".venv-local-%COMPUTERNAME%-2" ".venv-local-%COMPUTERNAME%-3") do (
    if not defined PY if exist "%%~E\Scripts\python.exe" set "PY=%%~E\Scripts\python.exe"
)
if not defined PY (
    echo No encuentro el Python de la ventana ^(.venv-local-%COMPUTERNAME%^). Abre Login Control una vez con iniciar.bat.
    exit /b 1
)
echo Python: %PY%
set "FALLOS=0"
echo.
echo === Pruebas unitarias (tests\) ===
"%PY%" -B -m unittest discover -s tests
if errorlevel 1 set /a FALLOS+=1
for %%B in (probar_ronda_instagram.py probar_ronda_facebook.py probar_envio_de_mensaje.py) do (
    echo.
    echo === %%B ===
    "%PY%" -B ".preparacion-pruebas\herramientas\%%B" > "%TEMP%\lc_%%~nB.txt" 2>&1
    if errorlevel 1 (
        set /a FALLOS+=1
        findstr /b /c:"FALLO" "%TEMP%\lc_%%~nB.txt"
    )
    findstr /r /c:"[0-9]/[0-9]* comprobaciones" /c:"[0-9]/[0-9]* casos" "%TEMP%\lc_%%~nB.txt"
)
echo.
if "%FALLOS%"=="0" (echo TODO CORRECTO) else (echo %FALLOS% bateria^(s^) con fallos: revisa arriba)
exit /b %FALLOS%
