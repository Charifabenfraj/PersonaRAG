# PersonaRAG - one-shot starter (Windows PowerShell)
# Usage: .\start.ps1   (from the repo root)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

Write-Host "[1/4] Infrastructure (Docker)..." -ForegroundColor Cyan
docker compose -f "$root\docker-compose.yml" up -d
if ($LASTEXITCODE -ne 0) { Write-Host "docker compose failed" -ForegroundColor Red; exit 1 }

Write-Host "[2/4] Waiting for backend port 8000..." -ForegroundColor Cyan
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline) {
    try {
        $r = Invoke-WebRequest -Uri "http://localhost:8000/health/live" -UseBasicParsing -TimeoutSec 2
        if ($r.StatusCode -eq 200) { break }
    } catch { Start-Sleep -Seconds 2 }
}

Write-Host "[3/4] Backend + Celery worker (auto)..." -ForegroundColor Cyan
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "  Backend already running on :8000 - skipping" -ForegroundColor DarkGray
} else {
    Start-Process -FilePath "$root\.venv\Scripts\python.exe" `
        -ArgumentList "-m","uvicorn","backend.app.main:app","--host","127.0.0.1","--port","8000" `
        -WorkingDirectory $root -WindowStyle Minimized
    # Celery worker starts automatically with the backend (lifespan in main.py)
}

Write-Host "[4/4] Frontend..." -ForegroundColor Cyan
if (Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "  Frontend already running on :3000 - skipping" -ForegroundColor DarkGray
} else {
    Start-Process -FilePath "cmd.exe" `
        -ArgumentList "/c","cd /d `"$root\frontend`" && npm run dev" `
        -WindowStyle Minimized
}

Start-Sleep -Seconds 5
Write-Host ""
Write-Host "PersonaRAG is starting:" -ForegroundColor Green
Write-Host "  Frontend : http://localhost:3000" -ForegroundColor Green
Write-Host "  API      : http://localhost:8000/docs" -ForegroundColor Green
Write-Host "  Celery   : auto-started with the backend (pool=solo)" -ForegroundColor Green
Write-Host ""
Write-Host "Stop everything: .\stop.ps1" -ForegroundColor DarkGray
