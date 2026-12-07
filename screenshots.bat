@echo off
chcp 65001 >nul
rem Screenshots of every window in every interface language -> tests\screens_ui.
rem Run it only when the game is closed: windows appear on screen for a few seconds.
rem Снимки всех окон на всех языках; запускайте, когда игра закрыта.
cd /d "%~dp0"
python tests\screens_ui.py
echo.
pause
