@echo off
setlocal enabledelayedexpansion

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
set "BACKEND_DIR=%ROOT_DIR%\backend"
set "FRONTEND_DIR=%ROOT_DIR%\frontend"

rem Ensure user-scope Node.js LTS path is available
if exist "%LOCALAPPDATA%\Programs\nodejs\node.exe" (
  set "PATH=%LOCALAPPDATA%\Programs\nodejs;%PATH%"
)

echo ============================================
echo   MailPilot — Smart Email Triage Startup
echo ============================================

where python >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python was not found on PATH. Please install Python 3.11+ first.
  pause
  exit /b 1
)

where node >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Node.js was not found on PATH. Please install Node.js LTS first.
  pause
  exit /b 1
)

if not exist "%BACKEND_DIR%\.venv\Scripts\python.exe" (
  echo [1/4] Creating backend Python virtual environment...
  python -m venv "%BACKEND_DIR%\.venv"
  if errorlevel 1 (
    echo [ERROR] Failed to create backend virtual environment.
    pause
    exit /b 1
  )
)

if not exist "%BACKEND_DIR%\.venv\Scripts\uvicorn.exe" (
  echo [2/4] Installing backend dependencies...
  "%BACKEND_DIR%\.venv\Scripts\python.exe" -m pip install -r "%BACKEND_DIR%\requirements.txt"
  if errorlevel 1 (
    echo [ERROR] Failed to install backend dependencies.
    pause
    exit /b 1
  )
) else (
  echo [2/4] Backend dependencies ready.
)

if not exist "%FRONTEND_DIR%\node_modules" (
  echo [3/4] Installing frontend dependencies...
  pushd "%FRONTEND_DIR%"
  call npm install
  if errorlevel 1 (
    popd
    echo [ERROR] Failed to install frontend dependencies.
    pause
    exit /b 1
  )
  popd
) else (
  echo [3/4] Frontend dependencies ready.
)

echo [4/4] Starting FastAPI backend and Vite frontend...
start "MailPilot Backend" cmd /k "cd /d ""%BACKEND_DIR%"" && "".venv\Scripts\python.exe"" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
start "MailPilot Frontend" cmd /k "cd /d ""%FRONTEND_DIR%"" && set ""PATH=%LOCALAPPDATA%\Programs\nodejs;%PATH%"" && call npm run dev"

if not "%MAILPILOT_SKIP_BROWSER%"=="1" (
  timeout /t 3 /nobreak >nul
  start "" "http://localhost:5173"
)

echo.
echo MailPilot is launching:
echo   Frontend: http://localhost:5173
echo   Backend:  http://127.0.0.1:8000
echo   API Docs: http://127.0.0.1:8000/docs
echo.
endlocal
