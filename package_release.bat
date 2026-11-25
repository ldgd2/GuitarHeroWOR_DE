@echo off
setlocal enabledelayedexpansion

echo ========================================================
echo  Guitar Hero: Warriors of Rock - Definitive Edition
echo  Generador de Paquete con Compresion
echo ========================================================
echo.

set "ROOT_DIR=%~dp0"
set "BIN_DIR=%ROOT_DIR%re-wor\out\build\win-amd64-relwithdebinfo"
set "RELEASE_DIR=%ROOT_DIR%release"

:: 1. Compilar y verificar que el ejecutable este actualizado
echo [1/4] Verificando compilacion del proyecto...
if not exist "%BIN_DIR%\Guitar Hero Warriors of Rock.exe" (
    echo [!] El binario no existe. Compilando primero...
    call "%ROOT_DIR%build.bat" || goto on_error
)

if not exist "%BIN_DIR%\Guitar Hero Warriors of Rock.exe" (
    echo [ERROR] No se encontro "Guitar Hero Warriors of Rock.exe".
    goto on_error
)

:: 2. Obtener fecha y hora actual en formato locale-independent
echo [2/4] Obteniendo fecha y hora actual...
for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HH-mm-ss"') do set "TIMESTAMP=%%I"
if not defined TIMESTAMP (
    set "TIMESTAMP=%DATE:~6,4%-%DATE:~3,2%-%DATE:~0,2%_%TIME:~0,2%-%TIME:~3,2%-%TIME:~6,2%"
    set "TIMESTAMP=!TIMESTAMP: =0!"
)

set "ZIP_NAME=GuitarHeroWOR_DE_%TIMESTAMP%.zip"
set "ZIP_PATH=%RELEASE_DIR%\%ZIP_NAME%"
set "STAGING_ROOT=%RELEASE_DIR%\staging"
set "STAGING_DIR=%STAGING_ROOT%\GuitarHeroWOR_DE"

echo     Paquete: %ZIP_NAME%
echo.

:: 3. Preparar directorio temporal de empaquetado
echo [3/4] Preparando archivos para distribucion...
if exist "%STAGING_ROOT%" rmdir /s /q "%STAGING_ROOT%"
mkdir "%STAGING_DIR%" 2>nul
mkdir "%STAGING_DIR%\qb" 2>nul
mkdir "%STAGING_DIR%\sandbox" 2>nul
mkdir "%STAGING_DIR%\mods" 2>nul

:: Copiar ejecutable principal
copy /y "%BIN_DIR%\Guitar Hero Warriors of Rock.exe" "%STAGING_DIR%\" >nul
if errorlevel 1 (
    echo [ERROR] No se pudo copiar el ejecutable.
    goto on_error
)

:: Copiar DLLs requeridas
copy /y "%BIN_DIR%\*.dll" "%STAGING_DIR%\" >nul

:: Copiar configuracion y shaders
if exist "%ROOT_DIR%re-wor\re_wor_de.toml" (
    copy /y "%ROOT_DIR%re-wor\re_wor_de.toml" "%STAGING_DIR%\" >nul
)
if exist "%ROOT_DIR%re-wor\sandbox\sandbox.hlsl" (
    copy /y "%ROOT_DIR%re-wor\sandbox\sandbox.hlsl" "%STAGING_DIR%\sandbox\" >nul
)

:: Copiar scripts QB compilados
if exist "%BIN_DIR%\qb" (
    copy /y "%BIN_DIR%\qb\*.qb.xen" "%STAGING_DIR%\qb\" >nul 2>nul
)

:: Copiar imagen base si existe
if exist "%BIN_DIR%\guest_image_82000000.bin" (
    copy /y "%BIN_DIR%\guest_image_82000000.bin" "%STAGING_DIR%\" >nul
)

:: Crear archivo de instrucciones
(
    echo Guitar Hero: Warriors of Rock - Definitive Edition
    echo =================================================
    echo.
    echo Instrucciones de inicio:
    echo 1. Ejecuta "Guitar Hero Warriors of Rock.exe".
    echo 2. Si tus datos del juego ("assets"^) estan en otra carpeta o disco,
    echo    el juego abrira una ventana para que selecciones la carpeta la primera vez.
    echo 3. La ruta se guardara automaticamente en "re_wor_de.toml".
    echo.
    echo Fecha de empaquetado: %TIMESTAMP%
) > "%STAGING_DIR%\LEEME.txt"

:: 4. Comprimir en archivo ZIP con fecha y hora
echo [4/4] Comprimiendo en "%ZIP_NAME%"...
if not exist "%RELEASE_DIR%" mkdir "%RELEASE_DIR%" 2>nul
if exist "%ZIP_PATH%" del /f /q "%ZIP_PATH%"

tar -a -c -f "%ZIP_PATH%" -C "%STAGING_ROOT%" GuitarHeroWOR_DE
if errorlevel 1 (
    echo [!] Fallo con tar, intentando compresion con PowerShell...
    powershell -NoProfile -Command "Compress-Archive -Path '%STAGING_ROOT%\GuitarHeroWOR_DE' -DestinationPath '%ZIP_PATH%' -Force"
    if errorlevel 1 goto on_error
)

:: Limpiar directorio temporal
rmdir /s /q "%STAGING_ROOT%" 2>nul

echo.
echo ========================================================
echo  [EXITO] Paquete generado satisfactoriamente:
echo  %ZIP_PATH%
echo ========================================================
goto end

:on_error
echo.
echo ========================================================
echo  [ERROR] Ocurrio un error al generar el paquete.
echo ========================================================

:end
echo.
if "%~1"=="" pause
