@echo off
setlocal
cd /d "%~dp0backend"

if not exist ".venv\Scripts\python.exe" (
  echo Backend neni nainstalovany. Nejdrive spustte setup.cmd.
  exit /b 1
)

set "WIFI_DATABASE_URL=sqlite+aiosqlite:///./wifi_localizer.db"
call ".venv\Scripts\alembic.exe" upgrade head || exit /b 1
call ".venv\Scripts\uvicorn.exe" app.main:create_app --factory --host 127.0.0.1 --port 8000

