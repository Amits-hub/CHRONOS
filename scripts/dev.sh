#!/usr/bin/env bash
set -e

# Warn if port 5433 is occupied by something other than Docker (Linux/macOS)
if command -v lsof >/dev/null 2>&1; then
    pid=$(lsof -t -i:5433 -sTCP:LISTEN 2>/dev/null || true)
    if [ -n "$pid" ]; then
        procName=$(ps -p $pid -o comm= 2>/dev/null || echo "PID $pid")
        if ! echo "$procName" | grep -qi "docker"; then
            echo "[WARN] Port 5433 is occupied by $procName (not detected as Docker). May conflict."
        fi
    fi
fi

echo "==> Starting Postgres container via Docker Compose..."
docker compose up -d

echo "==> Waiting for Postgres to accept connections..."
retries=45 # 90 seconds total (45 * 2s)
until docker exec chronos-db pg_isready -U chronos -d chronos >/dev/null 2>&1 || [ $retries -eq 0 ]; do
    sleep 2
    retries=$((retries - 1))
done

if [ $retries -eq 0 ]; then
    echo "Error: Postgres container failed to become ready."
    echo "Showing last 20 lines of logs for chronos-db:"
    docker logs --tail 20 chronos-db
    exit 1
fi

if [ -d ".venv" ]; then
    PYTHON=".venv/bin/python"
else
    PYTHON="python3"
fi

echo "==> Running database migrations (alembic upgrade head)..."
$PYTHON -m alembic upgrade head

# Ensure frontend .env exists
if [ ! -f "frontend/.env" ] && [ -f "frontend/.env.example" ]; then
    cp frontend/.env.example frontend/.env
fi

# Check clause count with proper error handling
set +e
clause_count_output=$($PYTHON -c "from db.session import get_session; from db.models import Clause; from sqlalchemy import func, select; s = get_session(); print(s.scalar(select(func.count()).select_from(Clause)) or 0); s.close()" 2>&1)
clause_exit=$?
set -e

if [ $clause_exit -ne 0 ]; then
    last_err=$(echo "$clause_count_output" | tail -n 1)
    echo "Error: $last_err"
    echo "database login failed: check DATABASE_URL in .env against POSTGRES_* in docker-compose.yml and look for another Postgres on the same port"
    exit 1
fi

clause_count=$(echo "$clause_count_output" | tail -n 1)

echo "Current clause count in database: $clause_count"
if [ "$clause_count" -eq "0" ]; then
    echo ""
    echo "[!] NOTICE: The clauses table is currently EMPTY."
    echo "A 3-release dataset for Title 01 Section 12.1 is expected (2015-12-18, 2022-05-04, 2022-12-29)."
    echo "To ingest the data and generate benchmarks, run:"
    echo "  $PYTHON -m scripts.ingest_title --title 01 --section 12.1"
    echo "  $PYTHON -m eval.benchmark --top-k 5 --cases both --out eval/eval_results.json"
    echo ""
else
    echo "Dataset ready: 3 releases of Title 01 Section 12.1 expected."
fi

echo "==> Starting backend on http://127.0.0.1:8000..."
$PYTHON -m uvicorn api.main:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

echo "==> Starting frontend dev server on http://localhost:5173..."
cd frontend
if [ ! -d "node_modules" ]; then
    npm install
fi
npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo "========================================================"
echo "CHRONOS is running!"
echo "  Frontend:    http://localhost:5173"
echo "  Backend API: http://127.0.0.1:8000"
echo "  API Docs:    http://127.0.0.1:8000/docs"
echo "Press Ctrl+C to terminate both servers."
echo "========================================================"

cleanup() {
    echo "Stopping servers..."
    kill $BACKEND_PID $FRONTEND_PID 2>/dev/null || true
    wait $BACKEND_PID $FRONTEND_PID 2>/dev/null || true
}

trap cleanup INT TERM EXIT
wait
