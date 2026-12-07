@echo off
chcp 65001 >nul
rem Выпуск: полная и лёгкая сборки, zip для игроков и SHA256SUMS.txt в папке ..\release.
rem Нужны: Python и пакеты из requirements.txt, плюс pyinstaller.
cd /d "%~dp0"
python release.py
if errorlevel 1 echo Выпуск не удался.
pause
