@echo off
setlocal
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\python.exe" (
  echo Projekt neni nainstalovany. Nejdrive spustte setup.cmd.
  pause
  exit /b 1
)
if not exist "frontend\node_modules" (
  echo Projekt neni nainstalovany. Nejdrive spustte setup.cmd.
  pause
  exit /b 1
)

start "Wi-Fi Zone Backend" cmd /k call "%~dp0start-backend.cmd"
start "Wi-Fi Zone Frontend" cmd /k call "%~dp0start-frontend.cmd"

echo Backend a frontend se spousteji v samostatnych oknech.
echo Dashboard: http://127.0.0.1:5173

