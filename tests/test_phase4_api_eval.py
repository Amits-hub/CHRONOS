"""Phase 4: FastAPI endpoints and evaluation benchmark."""

from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.deps import get_db
from api.main import app
from core.query import ClauseHit
from db.session import get_engine, get_session
from eval.benchmark import (
    hallucination_rate,
    is_temporally_valid,
    precision_at_k,
    report_to_dict,
    run_benchmark,
    standard_rag_search,
)
from eval.cases import EVAL_CASES


def _db_ready() -> bool:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            n = conn.execute(
                text(
                    "SELECT COUNT(*) FROM clauses c "
                    "JOIN sections s ON s.id = c.section_id "
                    "WHERE s.title = '01' AND s.section_number = '12.1'"
                )
            ).scalar()
            return int(n or 0) >= 10
    except Exception:  # noqa: BLE001
        return False


requires_live_data = pytest.mark.skipif(
    not _db_ready(),
    reason="Postgres with Title 01 §12.1 ingest not available",
)


def _fake_hit(
    *,
    key: str = "01:12.1:a::1",
    valid_from: date = date(2015, 12, 18),
    valid_to: date | None = date(2022, 5, 4),
) -> ClauseHit:
    vf = datetime(valid_from.year, valid_from.month, valid_from.day, tzinfo=timezone.utc)
    vt = (
        None
        if valid_to is None
        else datetime(valid_to.year, valid_to.month, valid_to.day, tzinfo=timezone.utc)
    )
    return ClauseHit(
        id=uuid4(),
        clause_key=key,
        section_id=uuid4(),
        title="01",
        section_number="12.1",
        reconstructed_path="a",
        raw_text="x",
        normalized_text="x",
        text_hash="h",
        valid_from=vf,
        valid_to=vt,
        is_active=valid_to is None,
    )


# ------------------------------------------------------------------ unit: metrics


def test_is_temporally_valid_half_open():
    hit = _fake_hit(valid_from=date(2015, 12, 18), valid_to=date(2022, 5, 4))
    assert is_temporally_valid(hit, date(2018, 1, 1))
    assert not is_temporally_valid(hit, date(2022, 5, 4))  # closed at boundary
    assert not is_temporally_valid(hit, date(2023, 1, 1))

    open_hit = _fake_hit(valid_from=date(2022, 5, 4), valid_to=None)
    assert is_temporally_valid(open_hit, date(2022, 5, 4))
    assert not is_temporally_valid(open_hit, date(2020, 1, 1))


def test_hallucination_rate_and_precision():
    expired = _fake_hit(valid_from=date(2015, 1, 1), valid_to=date(2020, 1, 1))
    current = _fake_hit(valid_from=date(2020, 1, 1), valid_to=None)
    as_of = date(2021, 6, 1)
    assert hallucination_rate([expired, current], as_of) == 0.5
    assert hallucination_rate([current], as_of) == 0.0

    relevant = frozenset({"01:12.1:a::1"})
    assert precision_at_k([current], relevant, k=5) == 1.0
    assert precision_at_k([_fake_hit(key="01:12.1:z::1")], relevant, k=5) == 0.0
    assert precision_at_k([], frozenset(), k=5) == 1.0
    assert precision_at_k([current], frozenset(), k=5) == 0.0


# ------------------------------------------------------------------ API


@pytest.fixture
def client():
    """TestClient with real DB session when available; else skips integration."""
    if not _db_ready():
        pytest.skip("Postgres with Title 01 §12.1 ingest not available")

    def _override_db():
        session = get_session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@requires_live_data
def test_health_endpoint(client: TestClient):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database"] == "up"
    assert body["clause_count"] >= 10


@requires_live_data
def test_as_of_endpoint(client: TestClient):
    r = client.get(
        "/api/v1/clauses/as-of",
        params={"section": "12.1", "as_of": "2018-06-01", "title": "01"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["count"] >= 1
    assert all(c["valid_from"][:10] <= "2018-06-01" for c in body["clauses"])
    # No post-rewrite-only leaf
    keys = {c["clause_key"] for c in body["clauses"]}
    assert "01:12.1:b.2.i::1" not in keys


@requires_live_data
def test_timeline_endpoint(client: TestClient):
    r = client.get(
        "/api/v1/clauses/timeline",
        params={"clause_key": "title01/sec12.1/para(a)"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["clause_key"] == "01:12.1:a::1"
    assert body["version_count"] >= 2
    types = [
        e["transition_type"]
        for v in body["versions"]
        for e in v["inbound"]
    ]
    assert "ADD" in types
    assert "SUBSTANTIVE_EDIT" in types


@requires_live_data
def test_search_endpoint(client: TestClient):
    r = client.post(
        "/api/v1/search",
        json={
            "query": "Federal Register paper microfiche",
            "as_of": "2018-06-01",
            "top_k": 3,
            "title": "01",
            "section": "12.1",
            "force_keyword": True,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["count"] >= 1
    assert "metadata" in body
    for hit in body["hits"]:
        assert hit["valid_from"][:10] <= "2018-06-01"
        if hit["valid_to"] is not None:
            assert hit["valid_to"][:10] > "2018-06-01"


@requires_live_data
def test_timeline_not_found(client: TestClient):
    r = client.get(
        "/api/v1/clauses/timeline",
        params={"clause_key": "01:99.9:zzz::1"},
    )
    assert r.status_code == 404


# ------------------------------------------------------------------ eval


@requires_live_data
def test_standard_rag_can_hallucinate_across_eras():
    session = get_session()
    try:
        # Query text unique to the *pre*-rewrite (a) body, but retrieve without as_of.
        hits = standard_rag_search(
            session,
            "Copies of the daily Federal Register in paper or microfiche",
            top_k=5,
            title="01",
            section="12.1",
        )
        assert hits
        # Asking as-of 2023: those pre-rewrite hits are hallucinations.
        rate = hallucination_rate(hits, date(2023, 1, 1))
        assert rate > 0.0
    finally:
        session.close()


@requires_live_data
def test_benchmark_chronos_zero_hallucination(tmp_path):
    session = get_session()
    try:
        report = run_benchmark(session, top_k=5, cases=EVAL_CASES)
    finally:
        session.close()

    assert report.case_count == len(EVAL_CASES)
    assert report.chronos_avg_hallucination_rate == 0.0
    # Standard RAG should be strictly worse on hallucination for this suite.
    assert report.standard_avg_hallucination_rate > report.chronos_avg_hallucination_rate

    out = tmp_path / "eval_results.json"
    payload = report_to_dict(report)
    out.write_text(__import__("json").dumps(payload), encoding="utf-8")
    assert out.exists()
    assert payload["summary"]["chronos_avg_hallucination_rate"] == 0.0
