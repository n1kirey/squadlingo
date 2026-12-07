@echo off
chcp 65001 >nul
rem Release: full and lite builds, zips for players and SHA256SUMS.txt in ..elease.
rem Requires Python, the packages from requirements.txt and pyinstaller.
rem Выпуск: обе сборки, zip и SHA256SUMS.txt в папке ..elease.
cd /d "%~dp0"
python release.py
if errorlevel 1 echo Release failed. / Выпуск не удался.
pause
