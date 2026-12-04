@echo off
setlocal
cd /d "%~dp0"

set "APP=%~dp0app.py"
set "PYTHON=%~dp0.venv\Scripts\python.exe"
set "URL=http://127.0.0.1:8502/"
set "HEALTH=http://127.0.0.1:8502/_stcore/health"

if not exist "%PYTHON%" (
    echo VacanSee's virtual environment was not found:
    echo   %PYTHON%
    echo Please keep this batch file in the project folder and restore the .venv folder.
    pause
    exit /b 1
)

curl.exe -fsS --max-time 2 "%HEALTH%" >nul 2>&1
if not errorlevel 1 goto open_dashboard

echo Starting VacanSee. Please wait while the dashboard loads...
start "VacanSee Local Server" cmd /k ""%PYTHON%" -m streamlit run "%APP%" --server.address 127.0.0.1 --server.port 8502"

for /l %%i in (1,1,30) do (
    curl.exe -fsS --max-time 2 "%HEALTH%" >nul 2>&1
    if not errorlevel 1 goto open_dashboard
    timeout /t 1 /nobreak >nul
)

echo The dashboard did not respond yet. Check the VacanSee Local Server window for an error.
echo You can still try opening %URL%
pause
exit /b 1

:open_dashboard
start "" "%URL%"
echo VacanSee is open in your browser.
exit /b 0
