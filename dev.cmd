@echo off
rem Double-clickable launcher for dev.ps1 (bypasses the PowerShell execution policy for this run only).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0dev.ps1" %*
pause
