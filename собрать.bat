@echo off
chcp 65001 >nul
rem Собирает полную программу в папку рядом с папкой исходников (имя — paths.APP_NAME).
rem Лёгкая сборка и zip для выпуска: упаковать.bat.
rem Нужны: Python и пакеты из requirements.txt, плюс pyinstaller.
cd /d "%~dp0"
python release.py --build-only full
if errorlevel 1 (
    echo Сборка не удалась.
)
pause
