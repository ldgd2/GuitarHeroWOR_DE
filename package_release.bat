@echo off
setlocal enabledelayedexpansion

rem   package_release.bat              el juego, ani\ y el formato de las canciones
rem   package_release.bat canciones    ademas, un zip por carpeta de mods\songs (varios GB)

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

:: Iconos de los juegos de la lista de canciones
if exist "%ROOT_DIR%re-wor\icon" xcopy /e /i /y /q "%ROOT_DIR%re-wor\icon" "%STAGING_DIR%\icon" >nul

:: Copiar configuracion y shaders (limpiando dispositivos locales para que el asistente inicial configure teclado/control)
if exist "%ROOT_DIR%re-wor\re_wor_de.toml" (
    copy /y "%ROOT_DIR%re-wor\re_wor_de.toml" "%STAGING_DIR%\" >nul
    powershell -NoProfile -Command "$p='%STAGING_DIR%\re_wor_de.toml'; $c=Get-Content -Raw -Path $p; $c=[regex]::Replace($c,'(?m)^(\s*(?:keyboard|keyboard_name|pad|pad_name|mic|mic_name)\s*=\s*)''[^'']*''','$1'''''); Set-Content -NoNewline -Path $p -Value $c"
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

:: Animacion comun de World Tour (para convertir canciones sin tener que extraer nada)
if exist "%ROOT_DIR%re-wor\ani\wt\juego.json" (
    xcopy /e /i /q /y "%ROOT_DIR%re-wor\ani" "%STAGING_DIR%\ani" >nul || goto on_error
) else (
    echo [!] Falta re-wor\ani\wt: el paquete ira sin ella ^(python tools\extraer_anim.py --src DATA^)
)

:: Formato de las canciones, con su plantilla
copy /y "%ROOT_DIR%re-wor\mods\LEEME.txt" "%STAGING_DIR%\mods\" >nul 2>nul
xcopy /e /i /q /y "%ROOT_DIR%re-wor\mods\songs\_plantilla" "%STAGING_DIR%\mods\songs\_plantilla" >nul || goto on_error
copy /y "%ROOT_DIR%re-wor\mods\songs\LEEME.md" "%STAGING_DIR%\mods\songs\" >nul || goto on_error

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
    echo 4. Canciones: una carpeta por cancion en "mods\songs". Formato en "mods\songs\LEEME.md".
    echo.
    echo Fecha de empaquetado: %TIMESTAMP%
) > "%STAGING_DIR%\LEEME.txt"

:: 4. Comprimir en archivo ZIP con fecha y hora
echo [4/4] Comprimiendo en "%ZIP_NAME%"...
if not exist "%RELEASE_DIR%" mkdir "%RELEASE_DIR%" 2>nul
if exist "%ZIP_PATH%" del /f /q "%ZIP_PATH%"

"%SystemRoot%\System32\tar.exe" -a -c -f "%ZIP_PATH%" -C "%STAGING_ROOT%" GuitarHeroWOR_DE
if errorlevel 1 (
    echo [!] Fallo con tar, intentando compresion con PowerShell...
    powershell -NoProfile -Command "Compress-Archive -Path '%STAGING_ROOT%\GuitarHeroWOR_DE' -DestinationPath '%ZIP_PATH%' -Force"
    if errorlevel 1 goto on_error
)

:: Limpiar directorio temporal
rmdir /s /q "%STAGING_ROOT%" 2>nul

:: Canciones: un zip por juego, que se descomprime encima de la carpeta del juego. Las carpetas de GHWT:DE sin convertir
:: (con .ini) no van.
if /i "%~1"=="canciones" (
    for /d %%G in ("%ROOT_DIR%re-wor\mods\songs\*") do (
        set "JUEGO=%%~nxG"
        if not "!JUEGO:~0,1!"=="_" if not exist "%%G\*.ini" (
            echo     Canciones: !JUEGO!...
            "%SystemRoot%\System32\tar.exe" -a -c -f "%RELEASE_DIR%\canciones_!JUEGO!_%TIMESTAMP%.zip" -C "%ROOT_DIR%re-wor" "mods/songs/!JUEGO!" || goto on_error
        )
    )
)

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
