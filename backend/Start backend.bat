@echo off
setlocal EnableDelayedExpansion
title Tour Proven Club Fitter - Backend

if "%~1" neq "run" (
    cmd /k "%~f0" run
    exit /b
)

cd /d "%~dp0"

REM Use python_path.txt if it exists (first line = path to python.exe)
set PYTHON_CMD=
if exist python_path.txt (
    set /p PYTHON_CMD=<python_path.txt
    REM Try running it; if it works, use it (avoids "if exist" with path that has dots)
    if defined PYTHON_CMD (
        "!PYTHON_CMD!" --version >nul 2>&1
        if not errorlevel 1 (
            set PYTHON_IS_PATH=1
            goto :run_server
        )
    )
    set PYTHON_CMD=
)

REM Refresh PATH from registry
set PYTHON_CMD=
for /f "skip=2 tokens=3*" %%a in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v Path 2^>nul') do set "SysPath=%%a %%b"
for /f "skip=2 tokens=3*" %%a in ('reg query "HKCU\Environment" /v Path 2^>nul') do set "UserPath=%%a %%b"
if defined SysPath set "Path=%SysPath%;"
if defined UserPath set "Path=%Path%;%UserPath%"

REM Add Python folders to PATH
if exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" set "Path=%Path%;%LOCALAPPDATA%\Programs\Python\Python314;%LOCALAPPDATA%\Programs\Python\Python314\Scripts"
if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set "Path=%Path%;%LOCALAPPDATA%\Programs\Python\Python313;%LOCALAPPDATA%\Programs\Python\Python313\Scripts"
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "Path=%Path%;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts"
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "Path=%Path%;%LOCALAPPDATA%\Programs\Python\Python311;%LOCALAPPDATA%\Programs\Python\Python311\Scripts"
if exist "%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe" set "Path=%Path%;%LOCALAPPDATA%\Python\pythoncore-3.14-64;%LOCALAPPDATA%\Python\pythoncore-3.14-64\Scripts"

REM Prefer venv then py/python
if exist .\.venv\Scripts\python.exe (
    set "PYTHON_CMD=.venv\Scripts\python.exe"
) else if exist venv_new\Scripts\python.exe (
    set "PYTHON_CMD=venv_new\Scripts\python.exe"
) else if exist venv\Scripts\python.exe (
    set "PYTHON_CMD=venv\Scripts\python.exe"
) else (
    where py >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_CMD=py -3"
    ) else (
        where python >nul 2>&1
        if not errorlevel 1 (
            set "PYTHON_CMD=python"
        ) else (
            if exist "%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe" set "PYTHON_CMD=%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe"
            if exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" set "PYTHON_CMD=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
            if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set "PYTHON_CMD=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
            if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYTHON_CMD=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
            if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PYTHON_CMD=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
            if exist "%ProgramFiles%\Python314\python.exe" set "PYTHON_CMD=%ProgramFiles%\Python314\python.exe"
            if exist "%ProgramFiles%\Python313\python.exe" set "PYTHON_CMD=%ProgramFiles%\Python313\python.exe"
            if exist "%ProgramFiles%\Python312\python.exe" set "PYTHON_CMD=%ProgramFiles%\Python312\python.exe"
            if exist "%ProgramFiles%\Python311\python.exe" set "PYTHON_CMD=%ProgramFiles%\Python311\python.exe"
        )
    )
)

REM RUN_PY: quoted path when it contains backslash (so "Craig Hudson" works)
set "RUN_PY=%PYTHON_CMD%"
echo %PYTHON_CMD% | findstr /R "\\" >nul 2>&1
if not errorlevel 1 set PYTHON_IS_PATH=1
if not defined PYTHON_IS_PATH set PYTHON_IS_PATH=0
if !PYTHON_IS_PATH!==1 set "RUN_PY=!PYTHON_CMD!"

!RUN_PY! --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo Python was not found.
    echo Edit backend\python_path.txt and put the full path to python.exe on the first line.
    echo Then run this again.
    echo.
    pause
    exit /b 1
)

:run_server
set "RUN_PY=%PYTHON_CMD%"
echo %PYTHON_CMD% | findstr /R "\\" >nul 2>&1
if not errorlevel 1 set PYTHON_IS_PATH=1
if not defined PYTHON_IS_PATH set PYTHON_IS_PATH=0
if !PYTHON_IS_PATH!==1 set "RUN_PY=!PYTHON_CMD!"

REM Install packages if not using a venv (venv paths contain Scripts)
echo %PYTHON_CMD% | findstr /R "Scripts" >nul 2>&1
if errorlevel 1 (
    echo Installing backend packages... This may take 1-2 minutes the first time.
    if !PYTHON_IS_PATH!==1 (call "!PYTHON_CMD!" -m pip install -r requirements.txt) else (!PYTHON_CMD! -m pip install -r requirements.txt)
    if errorlevel 1 (
        echo Pip install failed.
        pause
        exit /b 1
    )
    echo.
)

echo Starting backend on http://localhost:8001
echo Open http://localhost:8001/api/health in browser to check.
echo Press Ctrl+C to stop.
echo.
if !PYTHON_IS_PATH!==1 (call "!PYTHON_CMD!" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001) else (!PYTHON_CMD! -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001)
pause
