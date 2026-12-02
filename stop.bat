@echo off
rem Closes the server, website, worker and tunnel windows that start.bat opened,
rem and stops the Redis and Celery containers (their data is kept).
taskkill /FI "WINDOWTITLE eq AI Platform - *" /T /F >nul 2>&1
cd /d "%~dp0"
docker compose stop >nul 2>&1
echo Stopped.
timeout /t 3
