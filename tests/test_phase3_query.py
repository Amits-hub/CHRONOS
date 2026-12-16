"""Phase 3: point-in-time queries, timelines, and hybrid search."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from core.embeddings import HashingEmbeddingProvider
from core.query import (
    TemporalQueryEngine,
    normalize_clause_key_query,
    temporal_validity_clause,
)
from db.models import TransitionType
from db.session import get_engine

# Live Title 01 §12.1 corpus rewritten on 2022-05-04.
REWRITE = date(2022, 5, 4)
BEFORE = date(2018, 6, 1)
AFTER = date(2023, 1, 1)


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


def test_normalize_friendly_clause_key():
    assert normalize_clause_key_query("01:12.1:a::1") == "01:12.1:a::1"
    assert normalize_clause_key_query("title01/sec12.1/para(a)") == "01:12.1:a::1"
    assert normalize_clause_key_query("1/12.1/b") == "01:12.1:b::1"


def test_temporal_validity_predicate_compiles():
    """Guard against SQL shape regressions in the as-of filter."""
    engine = create_engine("sqlite://")
    # Compile against a generic dialect without executing.
    from sqlalchemy.dialects import postgresql

    compiled = temporal_validity_clause(BEFORE).compile(
        dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
    )
    sql = str(compiled).lower()
    assert "valid_from" in sql
    assert "valid_to" in sql


@requires_live_data
def test_point_in_time_accuracy_section_12_1():
    session = Session(bind=get_engine())
    try:
        engine = TemporalQueryEngine(session, embedder=HashingEmbeddingProvider())
        pre = engine.section_as_of("01", "12.1", BEFORE)
        post = engine.section_as_of("01", "12.1", AFTER)

        assert pre, "expected pre-rewrite clauses"
        assert post, "expected post-rewrite clauses"

        pre_keys = {h.clause_key for h in pre}
        post_keys = {h.clause_key for h in post}

        # Nested a.* distribution rules existed before 2022 rewrite only.
        assert any(k.startswith("01:12.1:a.") for k in pre_keys)
        assert not any(k.startswith("01:12.1:a.") for k in post_keys)

        # New leaf paths appear only after rewrite.
        assert "01:12.1:b.2.i::1" in post_keys
        assert "01:12.1:b.2.i::1" not in pre_keys

        # Shared key 'a' must resolve to different text_hash across eras.
        pre_a = next(h for h in pre if h.clause_key == "01:12.1:a::1")
        post_a = next(h for h in post if h.clause_key == "01:12.1:a::1")
        assert pre_a.text_hash != post_a.text_hash
        assert pre_a.valid_to is not None
        assert post_a.valid_to is None
        assert "Copies of the daily Federal Register" in pre_a.normalized_text
        assert "issued under the authority" in post_a.normalized_text
    finally:
        session.close()


@requires_live_data
def test_temporal_exclusion_no_future_versions():
    session = Session(bind=get_engine())
    try:
        engine = TemporalQueryEngine(session, embedder=HashingEmbeddingProvider())
        hits = engine.section_as_of("01", "12.1", BEFORE)
        assert hits
        for h in hits:
            assert h.valid_from.date() <= BEFORE
            if h.valid_to is not None:
                assert h.valid_to.date() > BEFORE
            # No 2022 rewrite rows may leak into an 2018 as-of query.
            assert h.valid_from.date() < REWRITE
    finally:
        session.close()


@requires_live_data
def test_timeline_order_and_transitions():
    session = Session(bind=get_engine())
    try:
        engine = TemporalQueryEngine(session, embedder=HashingEmbeddingProvider())
        events = engine.timeline(clause_key="title01/sec12.1/para(a)")
        assert len(events) >= 2

        dates = [e.clause.valid_from for e in events]
        assert dates == sorted(dates)

        # First version should be ADD inbound; later version SUBSTANTIVE_EDIT.
        first, last = events[0], events[-1]
        assert any(
            e.transition_type == TransitionType.ADD for e in first.inbound
        )
        assert any(
            e.transition_type == TransitionType.SUBSTANTIVE_EDIT
            for e in last.inbound
        )
        assert first.clause.valid_to is not None
        assert last.clause.valid_to is None
        assert last.clause.is_active is True
    finally:
        session.close()


@requires_live_data
def test_hybrid_search_respects_as_of_filter():
    session = Session(bind=get_engine())
    try:
        embedder = HashingEmbeddingProvider()
        engine = TemporalQueryEngine(session, embedder=embedder)

        # Seed embeddings for all §12.1 rows so vector path is exercised.
        n = engine.backfill_embeddings(title="01", section="12.1", only_missing=False)
        assert n >= 10

        # Phrase unique to the *pre*-rewrite (a) text.
        pre_hits = engine.hybrid_search(
            "Copies of the daily Federal Register in paper",
            BEFORE,
            top_k=3,
            title="01",
            section="12.1",
        )
        assert pre_hits
        assert all(h.valid_from.date() < REWRITE for h in pre_hits)
        assert all(
            h.valid_to is None or h.valid_to.date() > BEFORE for h in pre_hits
        )
        assert any("daily Federal Register" in h.normalized_text for h in pre_hits)

        # Same lexical query as-of after rewrite must not surface expired text.
        post_hits = engine.hybrid_search(
            "Copies of the daily Federal Register in paper",
            AFTER,
            top_k=5,
            title="01",
            section="12.1",
        )
        for h in post_hits:
            assert h.valid_from.date() <= AFTER
            assert h.valid_to is None or h.valid_to.date() > AFTER
            assert "daily Federal Register in paper" not in h.normalized_text

        # Keyword fallback still temporally bounded.
        kw = engine.hybrid_search(
            "subscription requests",
            AFTER,
            top_k=5,
            title="01",
            section="12.1",
            force_keyword=True,
        )
        assert kw
        assert all(h.match_mode == "keyword" for h in kw)
        assert all(h.valid_from.date() <= AFTER for h in kw)
    finally:
        session.close()
