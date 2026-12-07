@echo off
chcp 65001 >nul
rem Снимки всех окон на каждом языке интерфейса -> tests\screens_ui.
rem Запускайте, когда игра закрыта: окна на несколько секунд появятся на экране.
cd /d "%~dp0"
python tests\screens_ui.py
echo.
pause
