@echo off
rem Closes the server, website and worker windows that start.bat opened.
taskkill /FI "WINDOWTITLE eq AI Platform - *" /T /F >nul 2>&1
echo Stopped.
timeout /t 3
