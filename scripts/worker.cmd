@echo off
rem Runs the PC worker for start.bat. When it is not paired with this
rem server yet (first run, or a new database), it links itself to your
rem account with a one-time code from the server on this PC, then starts.
title AI Platform - worker
set "MANAGE=..\backend\.venv\Scripts\python ..\backend\manage.py"

:run
.venv\Scripts\aiplatform-worker run
rem Exit code 3 means "needs pairing"; anything else is a stop or an error.
if errorlevel 4 goto :stopped
if errorlevel 3 goto :pair
:stopped
echo.
echo The worker stopped. Press any key to start it again, or close this window.
pause >nul
goto :run

:pair
echo.
echo Linking this PC to your account...
set "CODE="
rem With only one account on the site, it is picked without asking.
for /f "delims=" %%c in ('%MANAGE% pairing_code 2^>nul') do set "CODE=%%c"
if defined CODE goto :do_pair
:ask_email
echo   Sign up on the website first if you have not. Then type your account
echo   email, or just press Enter if yours is the only account.
set "EMAIL="
set /p EMAIL=Email: 
if "%EMAIL%"=="" goto :pair
for /f "delims=" %%c in ('%MANAGE% pairing_code --email "%EMAIL%"') do set "CODE=%%c"
if not defined CODE goto :ask_email
:do_pair
.venv\Scripts\aiplatform-worker pair %CODE%
goto :run
