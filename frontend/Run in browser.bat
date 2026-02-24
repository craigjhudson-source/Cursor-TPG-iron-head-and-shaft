@echo off
title Tour Proven Club Fitter
cd /d "%~dp0"

REM Refresh PATH from registry (in case Node was installed after Cursor opened)
call :RefreshPath

where npm >nul 2>&1
if errorlevel 1 (
    echo.
    echo Node.js was not found in your PATH.
    echo.
    echo Please install Node.js from: https://nodejs.org/
    echo Choose the LTS version, then run this script again.
    echo.
    pause
    start https://nodejs.org/
    exit /b 1
)

echo Starting Tour Proven Club Fitter...
echo.
echo When you see "Local: http://localhost:5173" below, open that in your browser.
echo Press Ctrl+C to stop the server.
echo.
npm run dev
if errorlevel 1 pause
exit /b 0

:RefreshPath
set "Path=%Path%;"
for /f "tokens=2*" %%a in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v Path 2^>nul') do set "SysPath=%%b"
for /f "tokens=2*" %%a in ('reg query "HKCU\Environment" /v Path 2^>nul') do set "UserPath=%%b"
if defined SysPath set "Path=%SysPath%;"
if defined UserPath set "Path=%Path%;%UserPath%"
exit /b 0
