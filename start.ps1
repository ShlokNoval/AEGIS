$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $ScriptDir "backend\.venv\Scripts\python.exe"

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "Starting AEGIS Autonomous Intelligence Platform..." -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

if (Get-Command docker -ErrorAction SilentlyContinue) {
    Write-Host "[1/3] Starting Neo4j Knowledge Graph (Docker)..." -ForegroundColor Yellow
    docker compose up -d neo4j
} else {
    Write-Host "[1/3] Docker not installed; using persistent SQLite Knowledge Graph." -ForegroundColor Gray
}

Write-Host "[2/3] Starting FastAPI Backend (port 8000)..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$ScriptDir\backend'; & '$VenvPython' -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"

Write-Host "[3/3] Starting React Frontend (port 5173)..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$ScriptDir\frontend'; npm run dev"

Write-Host "===================================================" -ForegroundColor Green
Write-Host "ALL SYSTEMS GO!" -ForegroundColor Green
Write-Host "Frontend UI: http://localhost:5173"
Write-Host "Backend API: http://localhost:8000/docs"
Write-Host "===================================================" -ForegroundColor Green
