@echo off
REM AEGIS Full System Startup Script
REM Starts Neo4j (if Docker available), Backend API (.venv), and Frontend Dev Server

set "SCRIPT_DIR=%~dp0"
set "VENV_PYTHON=%SCRIPT_DIR%backend\.venv\Scripts\python.exe"

echo.
echo ====================================================
echo  AEGIS - Autonomous Multi-Agent Intelligence OS
echo ====================================================
echo.

REM 1. Optional Neo4j Container
where docker >nul 2>&1
if %ERRORLEVEL% equ 0 (
    docker ps 2>nul | findstr /i "aegis-neo4j" >nul
    if %ERRORLEVEL% equ 0 (
        echo [1/3] Neo4j container already running at http://localhost:7474
    ) else (
        echo [1/3] Starting Neo4j Knowledge Graph container...
        docker compose up -d neo4j
        timeout /t 4 /nobreak >nul
    )
) else (
    echo [1/3] Docker not detected - using persistent SQLite Knowledge Graph store.
)

REM 2. Start Backend API using backend\.venv explicitly
echo.
echo [2/3] Starting AEGIS Backend API on port 8000...
start "AEGIS Backend" cmd /k "cd /d "%SCRIPT_DIR%backend" && "%VENV_PYTHON%" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
timeout /t 3 /nobreak >nul

REM 3. Start Frontend Dev Server
echo.
echo [3/3] Starting AEGIS Frontend on port 5173...
start "AEGIS Frontend" cmd /k "cd /d "%SCRIPT_DIR%frontend" && npm run dev"

echo.
echo ====================================================
echo  All services launched!
echo  Frontend UI:    http://localhost:5173
echo  Backend API:    http://localhost:8000/docs
echo ====================================================
echo.
