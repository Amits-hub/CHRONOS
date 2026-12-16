# CHRONOS local development runner for Windows PowerShell
# One command: Postgres + migrations + Ollama + backend + frontend.
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path "$PSScriptRoot\..").Path
Set-Location $Root

Write-Host "`n===== CHRONOS dev launcher =====" -ForegroundColor Cyan

# ----------------------------------------------------------------- 1. Port 5433 conflict check
try {
    $conn = Get-NetTCPConnection -LocalPort 5433 -State Listen -ErrorAction SilentlyContinue
    if ($conn) {
        $ownerPid = $conn.OwningProcess
        $proc = Get-Process -Id $ownerPid -ErrorAction SilentlyContinue
        $procName = if ($proc) { $proc.ProcessName } else { "PID $ownerPid" }
        $isDocker = ($procName -like "*docker*") -or ($procName -eq "com.docker.backend")
        if (-not $isDocker) {
            Write-Host "[WARN] Port 5433 is occupied by $procName (not Docker). May conflict." -ForegroundColor Yellow
        }
    }
} catch { }

# ----------------------------------------------------------------- 2. Ollama: check, start if needed
$ollamaUp = $false
try {
    $ollama = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 2 -ErrorAction Stop
    $ollamaUp = $true
    $models = ($ollama.models | ForEach-Object { $_.name }) -join ", "
    Write-Host "[OK]   Ollama reachable. Models: $models" -ForegroundColor Green
} catch {
    Write-Host "[INFO] Ollama not reachable. Attempting to start..." -ForegroundColor Yellow
    if (Get-Command ollama -ErrorAction SilentlyContinue) {
        Start-Process powershell -ArgumentList "-NoExit","-Command","ollama serve"
        Start-Sleep -Seconds 5
        try {
            $ollama = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 3 -ErrorAction Stop
            $models = ($ollama.models | ForEach-Object { $_.name }) -join ", "
            Write-Host "[OK]   Ollama started. Models: $models" -ForegroundColor Green
            $ollamaUp = $true
        } catch {
            Write-Host "[WARN] Ollama still not reachable. LLM panel will show offline." -ForegroundColor Yellow
        }
    } else {
        Write-Host "[WARN] 'ollama' CLI not on PATH. Skipping." -ForegroundColor Yellow
    }
}

# ----------------------------------------------------------------- 3. Postgres via Docker
Write-Host "`n==> Starting Postgres container via Docker Compose..." -ForegroundColor Cyan
docker compose up -d

Write-Host "==> Waiting for Postgres to accept connections..." -ForegroundColor Cyan
$retries = 45
$ready = $false
while ($retries -gt 0) {
    docker exec chronos-db pg_isready -U chronos -d chronos 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $ready = $true; break }
    Start-Sleep -Seconds 2
    $retries--
}
if (-not $ready) {
    Write-Host "Error: Postgres container failed to become ready." -ForegroundColor Red
    docker logs --tail 20 chronos-db
    exit 1
}
Write-Host "[OK]   Postgres ready." -ForegroundColor Green

# ----------------------------------------------------------------- 4. Migrations
$pyExe = if (Test-Path ".venv\Scripts\python.exe") { (Resolve-Path ".venv\Scripts\python.exe").Path } else { "python" }
Write-Host "`n==> Running database migrations (alembic upgrade head)..." -ForegroundColor Cyan
& $pyExe -m alembic upgrade head

# ----------------------------------------------------------------- 5. Frontend .env
if (-not (Test-Path "frontend\.env") -and (Test-Path "frontend\.env.example")) {
    Copy-Item "frontend\.env.example" "frontend\.env"
}

# ----------------------------------------------------------------- 6. Clause count
try {
    $clauseCount = & $pyExe -c "from db.session import get_session; from db.models import Clause; from sqlalchemy import func, select; s = get_session(); print(s.scalar(select(func.count()).select_from(Clause)) or 0); s.close()" 2>&1
    if ($LASTEXITCODE -ne 0) { throw $clauseCount }
    $clauseCountInt = [int]$clauseCount
} catch {
    $lastErr = ($_.Exception.Message -split "`n")[-1]
    Write-Host "Error: $lastErr" -ForegroundColor Red
    Write-Host "Check DATABASE_URL in .env against POSTGRES_* in docker-compose.yml." -ForegroundColor Red
    exit 1
}

if ($clauseCountInt -eq 0) {
    Write-Host "[WARN] clauses table is EMPTY." -ForegroundColor Yellow
    Write-Host "       Run: $pyExe -m scripts.ingest_title --title 01 --section 12.1" -ForegroundColor White
} else {
    Write-Host "[OK]   $clauseCountInt clause versions in DB." -ForegroundColor Green
}

# ----------------------------------------------------------------- 7. Frontend deps
Push-Location frontend
if (-not (Test-Path "node_modules")) {
    Write-Host "`n==> Installing frontend dependencies (first run only)..." -ForegroundColor Cyan
    npm install
}
Pop-Location

# ----------------------------------------------------------------- 8. Launch backend + frontend in separate windows
Write-Host "`n==> Launching backend and frontend in separate windows..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$Root'; & '$pyExe' -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload"
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$Root\frontend'; npm run dev"

# ----------------------------------------------------------------- 9. Wait until both respond
function Wait-Http($url, $name, $timeoutSec = 40) {
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $null = Invoke-WebRequest -Uri $url -TimeoutSec 2 -UseBasicParsing -ErrorAction Stop
            Write-Host "[OK]   $name is up" -ForegroundColor Green
            return $true
        } catch { Start-Sleep -Milliseconds 800 }
    }
    Write-Host "[WARN] $name did not respond within ${timeoutSec}s" -ForegroundColor Yellow
    return $false
}
Write-Host "`n==> Waiting for services to come online..." -ForegroundColor Cyan
$backendOk  = Wait-Http "http://127.0.0.1:8000/api/v1/health" "Backend"  40
$frontendOk = Wait-Http "http://127.0.0.1:5173"              "Frontend" 60

# ----------------------------------------------------------------- 10. Summary
$ok = "[OK]"; $down = "[DOWN]"
Write-Host "`n========================================================" -ForegroundColor Green
Write-Host " CHRONOS is running" -ForegroundColor Green
Write-Host "========================================================" -ForegroundColor Green
Write-Host ("  Frontend     http://localhost:5173      {0}" -f $(if ($frontendOk) {$ok} else {$down})) -ForegroundColor $(if ($frontendOk) {"Green"} else {"Yellow"})
Write-Host ("  Backend      http://127.0.0.1:8000      {0}" -f $(if ($backendOk)  {$ok} else {$down})) -ForegroundColor $(if ($backendOk)  {"Green"} else {"Yellow"})
Write-Host  "  API docs     http://127.0.0.1:8000/docs"
Write-Host ("  Ollama       http://127.0.0.1:11434     {0}" -f $(if ($ollamaUp)  {$ok} else {$down})) -ForegroundColor $(if ($ollamaUp)  {"Green"} else {"Yellow"})
Write-Host "========================================================" -ForegroundColor Green
Write-Host " Stop: .\scripts\stop.ps1 (or close the spawned windows)" -ForegroundColor DarkGray