$ErrorActionPreference = "Continue"
Write-Host "==> Stopping Postgres..." -ForegroundColor Cyan
docker compose down

Write-Host "==> Stopping backend and frontend..." -ForegroundColor Cyan
foreach ($port in 8000, 5173) {
    try {
        $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        foreach ($c in $conns) {
            $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
            if ($p -and ($p.ProcessName -match "python|node")) {
                Write-Host "  Stopping $($p.ProcessName) (PID $($p.Id)) on port $port" -ForegroundColor Yellow
                Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
            }
        }
    } catch { }
}
Write-Host "[OK]   Stopped. Ollama left running." -ForegroundColor Green
