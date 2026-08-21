@echo off
setlocal
cd /d "%~dp0frontend"

if not exist "node_modules" (
  echo Frontend neni nainstalovany. Nejdrive spustte setup.cmd.
  exit /b 1
)

call npm.cmd run dev -- --host 127.0.0.1 --port 5173

