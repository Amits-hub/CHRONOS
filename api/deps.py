"""FastAPI dependency helpers."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy.orm import Session

from core.embeddings import HashingEmbeddingProvider, get_default_embedder
from core.query import TemporalQueryEngine
from db.session import get_session


def get_db() -> Generator[Session, None, None]:
    session = get_session()
    try:
        yield session
    finally:
        session.close()


def get_query_engine(session: Session) -> TemporalQueryEngine:
    """Prefer semantic embedder when installed; else hashing fallback."""
    try:
        embedder = get_default_embedder(prefer_semantic=True)
    except Exception:  # noqa: BLE001
        embedder = HashingEmbeddingProvider()
    return TemporalQueryEngine(session, embedder=embedder)
