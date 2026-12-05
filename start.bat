@echo off
rem One click to run everything on this PC: server, website, worker and
rem the tunnel that lets Telegram reach the server.
rem Safe to run every time. The first run installs what is missing.
setlocal
title AI Platform - starting
cd /d "%~dp0"

echo [1/8] Getting the latest code...
git pull --ff-only
if errorlevel 1 echo     Could not update. Starting the version you already have.

echo [2/8] Checking Python 3.12 and Node.js...
py -3.12 --version >nul 2>&1
if errorlevel 1 goto :no_python
node -v >nul 2>&1
if errorlevel 1 goto :no_node
for /f "tokens=1 delims=v." %%v in ('node -v') do set NODE_MAJOR=%%v
if %NODE_MAJOR% LSS 22 goto :no_node

echo [3/8] Preparing the server...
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

echo [4/8] Starting Redis and Celery in Docker...
rem Redis is the task queue, cache and WebSocket layer; the Celery worker
rem sends polls to Telegram in the background (D-31), and beat runs the
rem scheduled clean-up (D-32). They run in Docker Desktop, because Celery
rem does not support Windows.
docker info >nul 2>&1
if errorlevel 1 goto :no_docker
docker compose up -d --build --wait redis celery-worker celery-beat
if errorlevel 1 goto :failed

echo [5/8] Preparing the website...
pushd frontend
call npm install --no-audit --no-fund --loglevel=error
if errorlevel 1 goto :failed_in_folder
popd

echo [6/8] Preparing the worker...
if exist worker\.venv\Scripts\python.exe goto :worker_update
py -3.12 -m venv worker\.venv
rem The 0.3.2 CPU wheel is the one that runs on this PC (no compiler needed).
worker\.venv\Scripts\python -m pip install -q --disable-pip-version-check "llama-cpp-python==0.3.2" --only-binary llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
if errorlevel 1 goto :failed
:worker_update
worker\.venv\Scripts\python -m pip install -q --disable-pip-version-check -e worker
if errorlevel 1 goto :failed

echo [7/8] Opening the Telegram tunnel...
rem A Cloudflare quick tunnel gives the server a public https address, so
rem Telegram can pass on /quiz messages (D-28). No account needed. The
rem address is new on every start; the server tells Telegram each time.
set TELEGRAM_WEBHOOK_URL=
if exist tools\cloudflared.exe goto :tunnel_start
if not exist tools mkdir tools
echo     Downloading cloudflared (first run only, about 60 MB)...
curl -sSfL -o tools\cloudflared.part https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe
if errorlevel 1 goto :tunnel_failed
move /y tools\cloudflared.part tools\cloudflared.exe >nul
:tunnel_start
if exist tools\tunnel.log del tools\tunnel.log
start "AI Platform - tunnel" /min cmd /c tools\cloudflared.exe tunnel --no-autoupdate --url http://localhost:8000 --logfile tools\tunnel.log
set TRIES=0
:wait_tunnel
timeout /t 2 /nobreak >nul
for /f "usebackq delims=" %%u in (`powershell -NoProfile -Command "$m = Select-String -Path 'tools\tunnel.log' -Pattern 'https://[a-z0-9]+(-[a-z0-9]+)+\.trycloudflare\.com' -ErrorAction SilentlyContinue | Select-Object -First 1; if ($m) { $m.Matches[0].Value }"`) do set TELEGRAM_WEBHOOK_URL=%%u
if defined TELEGRAM_WEBHOOK_URL goto :tunnel_up
set /a TRIES+=1
if %TRIES% LSS 15 goto :wait_tunnel
:tunnel_failed
echo     No tunnel this time, so bots only send polls (no /quiz messages).
goto :start_apps
:tunnel_up
echo     Telegram can reach this PC at %TELEGRAM_WEBHOOK_URL%

:start_apps
echo [8/8] Starting the server, website and worker...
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
rem Point every Telegram bot at this start's tunnel address (or switch it off).
pushd backend
.venv\Scripts\python manage.py telegram_webhooks
popd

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

:no_docker
echo     Docker is not running. Open Docker Desktop, wait until it says it is running, then run start.bat again.
echo     (Install it from docker.com if you do not have it yet.)
pause
exit /b 1

:no_node
echo     Node.js 22 or newer is missing (the Angular website needs it). Install the LTS version from nodejs.org, then run start.bat again.
pause
exit /b 1

:failed_in_folder
popd
:failed
echo.
echo     Setup stopped because of the error above. Fix it, or send it to Claude, then run start.bat again.
pause
exit /b 1
