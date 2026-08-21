@echo off
setlocal
cd /d "%~dp0"

echo [1/3] Backend testy
cd /d "%~dp0backend"
if not exist ".tmp" mkdir ".tmp"
set "TMP=%CD%\.tmp"
set "TEMP=%CD%\.tmp"
".venv\Scripts\python.exe" -m pytest -q --basetemp ".tmp\pytest" -o cache_dir=".tmp\pytest-cache" || exit /b 1

echo [2/3] Parser doplnku
cd /d "%~dp0collector-extension"
node --test || exit /b 1

echo [3/3] Frontend testy, lint a build
cd /d "%~dp0frontend"
call npm.cmd test -- --run || exit /b 1
call npm.cmd run lint || exit /b 1
call npm.cmd run build || exit /b 1

echo.
echo Vsechny kontroly prosly.
