@echo off
cd /d "%~dp0"
echo === Membangun dan Menginstal ClipSnap ===
if not exist "dist\ClipSnap\ClipSnap.exe" (
    if exist ".venv\Scripts\python.exe" (
        ".venv\Scripts\python.exe" build.py
    ) else (
        python build.py
    )
    if errorlevel 1 (
        echo Gagal membangun ClipSnap.
        pause
        exit /b 1
    )
)
powershell -ExecutionPolicy Bypass -File "%~dp0install_clipsnap.ps1"
if errorlevel 1 (
    echo Gagal menginstal ClipSnap.
    pause
    exit /b 1
)
echo.
echo ClipSnap siap digunakan! Anda bisa membukanya dari Start Menu atau Desktop.
pause
