@echo off
rem Runs the PC worker. If it is not paired with this server yet (or its
rem token was rejected), asks for a pairing code and tries again.
title AI Platform - worker
:run
.venv\Scripts\aiplatform-worker run
echo.
echo The worker stopped. If it says "Not paired" or "rejected", pair it:
echo   1. On the website, log in and open Dashboard ^> Add a worker.
echo   2. Paste the code here.
set "CODE="
set /p CODE=Pairing code (or press Enter to try again): 
if not "%CODE%"=="" .venv\Scripts\aiplatform-worker pair %CODE%
goto :run
