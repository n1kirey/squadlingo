@echo off
chcp 65001 >nul
rem Builds the full program into a folder next to the source folder (name from paths.APP_NAME).
rem Lite build, zips and checksums for a release: pack.bat.
rem Requires Python, the packages from requirements.txt and pyinstaller.
rem Собирает полную программу рядом с папкой исходников; выпуск целиком — pack.bat.
cd /d "%~dp0"
python release.py --build-only full
if errorlevel 1 (
    echo Build failed. / Сборка не удалась.
)
pause
