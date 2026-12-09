@echo off
cd /d "%~dp0"
py -3.11 run_overlay.py
if errorlevel 1 (
    echo.
    echo Khong khoi dong duoc ung dung. Kiem tra Python 3.11 va cac thu vien trong cach_chay.md.
    pause
)
