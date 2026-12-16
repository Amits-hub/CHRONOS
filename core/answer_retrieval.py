"""Adapter from answer.py to TemporalQueryEngine and the standard-RAG baseline."""
from __future__ import annotations

from datetime import date as _date

from sqlalchemy.orm import Session

from core.answer import Retriever
from core.query import ClauseHit, TemporalQueryEngine


def make_retriever(session: Session, mode: str) -> Retriever:
    """Return (question, as_of, mode, top_k) -> list[ClauseHit] for the given mode.

    chronos              → TemporalQueryEngine.hybrid_search (bitemporal filter)
    unfiltered_prompted  → eval.benchmark.standard_rag_search (no temporal filter,
                           same baseline the Phase 4 benchmark already scores)
    """
    if mode not in ("chronos", "unfiltered_prompted"):
        raise ValueError(f"Unknown mode: {mode}")

    if mode == "chronos":
        engine = TemporalQueryEngine(session, embedder=None)  # keyword path

        def _chronos(question: str, as_of: str, _mode: str, top_k: int) -> list[ClauseHit]:
            return engine.hybrid_search(
                question,
                _date.fromisoformat(as_of),
                top_k=top_k,
                force_keyword=True,
            )

        return _chronos
    
    from eval.benchmark import standard_rag_search

    def _unfiltered(question: str, as_of: str, _mode: str, top_k: int) -> list[ClauseHit]:
        return standard_rag_search(session, question, top_k=top_k)

    return _unfiltered