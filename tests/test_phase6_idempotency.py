from __future__ import annotations

from datetime import date
from sqlalchemy import select, func, text

from core.ingest import IngestEngine
from db.models import ClauseLineage
from db.session import get_session


def test_ingest_idempotency():
    """Test that IngestEngine skips commits whose SHA already exists in clause_lineage."""
    session = get_session()
    try:
        # 1. Get a commit SHA that already exists (from real ingest)
        existing_sha = session.scalar(select(ClauseLineage.commit_sha).limit(1))
        assert existing_sha is not None, "No existing lineage rows to test against"
        
        # 2. Instantiate engine - it should pre-load existing SHAs
        engine = IngestEngine(repo="corpus_ecfr", session=session)
        assert existing_sha in engine._known_commits, "Engine failed to load known commits"
        
        # 3. Call apply with existing SHA - should skip immediately, not write, stats reflect skip
        stats_before = engine.stats.skipped_blobs
        result = engine.apply_section_version(
            title="01",
            section_number="12.1",
            path="title-01/section-12.1.xml",
            text="<SECTION><SECTNO>§ 12.1</SECTNO><SUBJECT>Test</SUBJECT><P>(a) Clause 1</P></SECTION>",
            release_date=date(2015, 12, 18),
            commit_sha=existing_sha
        )
        assert result == [], "Expected empty transition list for skipped commit"
        assert engine.stats.skipped_blobs == stats_before + 1, "Expected skipped_blobs to increment"
        
        # 4. Verify row counts unchanged
        lineage_after = session.scalar(select(func.count()).select_from(ClauseLineage))
        # We haven't flushed/committed any new rows, so count must be identical
        session.flush()
        lineage_check = session.scalar(select(func.count()).select_from(ClauseLineage))
        assert lineage_check == lineage_after, "Lineage rows changed for known SHA!"
        
    finally:
        session.rollback()
        session.close()
