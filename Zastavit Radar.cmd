@echo off
setlocal
title Radar - stop
cd /d "%~dp0"

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop-radar.ps1"
if errorlevel 1 pause
