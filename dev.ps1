# Starts the whole dev stack: PostgreSQL (Docker), FastAPI backend (:8000) and Vite frontend (:5173).
# Backend and frontend each open in their own PowerShell window; close a window (or Ctrl+C) to stop it.
# Usage:  .\dev.ps1        (or double-click / run dev.cmd, which bypasses the execution policy)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

function Test-PortListening([int]$port) {
    $null -ne (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
}

# ---- 1. Database ----
Write-Host '[1/3] PostgreSQL' -ForegroundColor Cyan
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Docker is not running. Start Docker Desktop, wait for it to be ready, then run this script again.' -ForegroundColor Red
    exit 1
}
Push-Location $root
try { docker compose up -d db | Out-Host } finally { Pop-Location }
if ($LASTEXITCODE -ne 0) { Write-Host 'docker compose failed.' -ForegroundColor Red; exit 1 }

$status = ''
for ($i = 0; $i -lt 30; $i++) {
    $status = (docker inspect -f '{{.State.Health.Status}}' erc-postgres).Trim()
    if ($status -eq 'healthy') { break }
    Start-Sleep -Seconds 2
}
if ($status -ne 'healthy') { Write-Host "Database not healthy (status: $status)." -ForegroundColor Red; exit 1 }
Write-Host '      database is healthy on :5432' -ForegroundColor Green

# ---- 2. Backend ----
Write-Host '[2/3] Backend' -ForegroundColor Cyan
if (Test-PortListening 8000) {
    Write-Host '      something is already listening on :8000; skipping' -ForegroundColor Yellow
} else {
    if (-not (Test-Path $python)) {
        Write-Host '      creating backend\.venv and installing requirements (first run only)...'
        Push-Location $backend
        try {
            python -m venv .venv
            & $python -m pip install -r requirements.txt
        } finally { Pop-Location }
    }
    Start-Process powershell -WorkingDirectory $backend -ArgumentList @(
        '-NoExit', '-Command',
        "`$Host.UI.RawUI.WindowTitle = 'ERC backend :8000'; & '.\.venv\Scripts\python.exe' -m uvicorn app.main:app --reload --port 8000"
    )
    Write-Host -NoNewline '      waiting for the API (loading the road graph)'
    $ok = $false
    for ($i = 0; $i -lt 90; $i++) {
        # 127.0.0.1, not localhost: uvicorn listens on IPv4 only and PS 5.1 tries ::1 first. No proxy for local calls.
        try {
            $req = [System.Net.WebRequest]::Create('http://127.0.0.1:8000/api/health')
            $req.Proxy = $null; $req.Timeout = 2000
            $req.GetResponse().Close()
            $ok = $true; break
        } catch { Write-Host -NoNewline '.'; Start-Sleep -Seconds 1 }
    }
    Write-Host ''
    if ($ok) { Write-Host '      backend is up on :8000' -ForegroundColor Green }
    else { Write-Host '      backend did not answer yet; check its window for errors' -ForegroundColor Yellow }
}

# ---- 3. Frontend ----
Write-Host '[3/3] Frontend' -ForegroundColor Cyan
if (Test-PortListening 5173) {
    Write-Host '      something is already listening on :5173; skipping' -ForegroundColor Yellow
} else {
    $install = if (Test-Path (Join-Path $frontend 'node_modules')) { '' } else { 'npm install; ' }
    Start-Process powershell -WorkingDirectory $frontend -ArgumentList @(
        '-NoExit', '-Command',
        "`$Host.UI.RawUI.WindowTitle = 'ERC frontend :5173'; ${install}npm run dev"
    )
    Write-Host '      frontend starting in its own window' -ForegroundColor Green
}

Write-Host ''
Write-Host 'App:      http://localhost:5173'
Write-Host 'API docs: http://localhost:8000/docs'
Write-Host 'Stop: close the backend/frontend windows; "docker stop erc-postgres" stops the database.'
