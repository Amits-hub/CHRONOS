"""Tests for Phase 5 frontend API endpoints and CORS configuration."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import uuid4

from fastapi.testclient import TestClient

from api.deps import get_db
from api.main import BENCHMARK_PATH, app
from db.models import Clause, Section


def test_cors_headers():
    client = TestClient(app)
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_benchmark_endpoint(tmp_path, monkeypatch):
    client = TestClient(app)
    # 1. Existing benchmark file test
    if BENCHMARK_PATH.is_file():
        response = client.get("/api/v1/benchmark")
        assert response.status_code == 200
        data = response.json()
        assert "cases" in data
        assert "summary" in data
        assert "case_count" in data

    # 2. Test 404 when file does not exist
    monkeypatch.setattr("api.main.BENCHMARK_PATH", tmp_path / "nonexistent.json")
    resp_404 = client.get("/api/v1/benchmark")
    assert resp_404.status_code == 404
    assert "eval_results.json" in resp_404.json()["detail"]


def test_search_baseline_endpoint(tmp_path, monkeypatch):
    client = TestClient(app)
    monkeypatch.setattr("api.main.BENCHMARK_PATH", tmp_path / "nonexistent.json")

    mock_sec = Section(
        id=uuid4(),
        document_id=uuid4(),
        title="01",
        section_number="12.1",
    )
    mock_clause = Clause(
        id=uuid4(),
        section_id=mock_sec.id,
        clause_key="01:12.1:a::1",
        reconstructed_path="a",
        raw_text="Copies of the daily Federal Register in paper or microfiche",
        normalized_text="Copies of the daily Federal Register in paper or microfiche",
        text_hash="abc123hash",
        valid_from=datetime(2018, 1, 1, tzinfo=timezone.utc),
        valid_to=datetime(2020, 1, 1, tzinfo=timezone.utc),
        is_active=False,
        transaction_time=datetime(2018, 1, 1, 12, 0, tzinfo=timezone.utc),
    )

    mock_session = MagicMock()
    mock_session.execute.return_value.all.return_value = [(mock_clause, mock_sec)]

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        payload = {
            "query": "daily Federal Register",
            "as_of": "2018-06-01",
            "top_k": 5,
            "title": "01",
            "section": "12.1",
            "force_keyword": True,
        }
        resp = client.post("/api/v1/search/baseline", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["query"] == "daily Federal Register"
        assert data["as_of"] == "2018-06-01"
        assert data["metadata"]["baseline"] is True
        assert len(data["hits"]) == 1
        hit = data["hits"][0]
        assert hit["clause_key"] == "01:12.1:a::1"
        assert "valid_from" in hit
        assert "valid_to" in hit
        assert "transaction_time" in hit
        assert hit["match_mode"] == "keyword"

    finally:
        app.dependency_overrides.pop(get_db, None)
