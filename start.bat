@echo off
rem One click to run everything on this PC: server, website and worker.
rem Safe to run every time. The first run installs what is missing.
setlocal
title AI Platform - starting
cd /d "%~dp0"

echo [1/6] Getting the latest code...
git pull --ff-only
if errorlevel 1 echo     Could not update. Starting the version you already have.

echo [2/6] Checking Python 3.12 and Node.js...
py -3.12 --version >nul 2>&1
if errorlevel 1 goto :no_python
node -v >nul 2>&1
if errorlevel 1 goto :no_node
for /f "tokens=1 delims=v." %%v in ('node -v') do set NODE_MAJOR=%%v
if %NODE_MAJOR% LSS 20 goto :no_node

echo [3/6] Preparing the server...
if not exist backend\.venv\Scripts\python.exe py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -q --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 goto :failed
backend\.venv\Scripts\python scripts\setup_env.py
if errorlevel 1 goto :failed
pushd backend
.venv\Scripts\python manage.py migrate --noinput
if errorlevel 1 goto :failed_in_folder
.venv\Scripts\python manage.py seed_demo
if errorlevel 1 goto :failed_in_folder
popd

echo [4/6] Preparing the website...
pushd frontend
call npm install --no-audit --no-fund --loglevel=error
if errorlevel 1 goto :failed_in_folder
popd

echo [5/6] Preparing the worker...
if exist worker\.venv\Scripts\python.exe goto :worker_update
py -3.12 -m venv worker\.venv
rem The 0.3.2 CPU wheel is the one that runs on this PC (no compiler needed).
worker\.venv\Scripts\python -m pip install -q --disable-pip-version-check "llama-cpp-python==0.3.2" --only-binary llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
if errorlevel 1 goto :failed
:worker_update
worker\.venv\Scripts\python -m pip install -q --disable-pip-version-check -e worker
if errorlevel 1 goto :failed

echo [6/6] Starting the server, website and worker...
start "AI Platform - server" /D backend cmd /k .venv\Scripts\python manage.py runserver 8000
start "AI Platform - website" /D frontend cmd /k npm run dev

set TRIES=0
:wait_server
timeout /t 2 /nobreak >nul
curl -s -o nul http://127.0.0.1:8000/api/health/
if not errorlevel 1 goto :server_up
set /a TRIES+=1
if %TRIES% LSS 30 goto :wait_server
echo     The server did not start. Check the "AI Platform - server" window.
goto :done
:server_up
start "AI Platform - worker" /D worker cmd /k call ..\scripts\worker.cmd

set TRIES=0
:wait_website
timeout /t 2 /nobreak >nul
curl -s -o nul http://localhost:3000/
if not errorlevel 1 goto :website_up
set /a TRIES+=1
if %TRIES% LSS 60 goto :wait_website
echo     The website did not start. Check the "AI Platform - website" window.
goto :done
:website_up
start "" http://localhost:3000/

echo.
echo All running. Website: http://localhost:3000
echo To stop everything, double-click stop.bat.
:done
timeout /t 10
exit /b 0

:no_python
echo     Python 3.12 is missing. Install it from python.org, then run start.bat again.
pause
exit /b 1

:no_node
echo     Node.js 20 or newer is missing. Install the LTS version from nodejs.org, then run start.bat again.
pause
exit /b 1

:failed_in_folder
popd
:failed
echo.
echo     Setup stopped because of the error above. Fix it, or send it to Claude, then run start.bat again.
pause
exit /b 1
