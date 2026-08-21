@echo off
setlocal
cd /d "%~dp0"

if not exist "Radar.exe" (
  echo Radar.exe nebyl nalezen.
  pause
  exit /b 1
)

start "" "%~dp0Radar.exe"
