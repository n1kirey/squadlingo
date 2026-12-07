@echo off
chcp 65001 >nul
rem Проверки программы без игры. Нужен Python с пакетами из requirements.txt.
cd /d "%~dp0"
python tests\run_all.py
echo.
pause
