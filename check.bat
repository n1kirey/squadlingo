@echo off
chcp 65001 >nul
rem Runs all tests, no game needed. Requires Python with the packages from requirements.txt.
rem Проверки программы без игры. Нужен Python с пакетами из requirements.txt.
cd /d "%~dp0"
python testsun_all.py
echo.
pause
