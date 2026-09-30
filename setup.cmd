@echo off
setlocal
cd /d "%~dp0"

echo [1/4] Vytvarim Python virtualni prostredi...
if not exist "backend\.venv\Scripts\python.exe" (
  py -3.13 -m venv "backend\.venv" || exit /b 1
)

echo [2/4] Instaluji backend...
"backend\.venv\Scripts\python.exe" -m pip install -e "backend[dev]" || exit /b 1

echo [3/4] Instaluji frontend...
cd /d "%~dp0frontend"
call npm.cmd ci || exit /b 1

echo [4/4] Sestavuji webove rozhrani...
call npm.cmd run build || exit /b 1

echo.
echo Instalace dokoncena. Spustte start-app.cmd.

