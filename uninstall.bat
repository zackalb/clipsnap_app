@echo off
cd /d "%~dp0"
powershell -ExecutionPolicy Bypass -File "%~dp0install_clipsnap.ps1" -Uninstall
pause
