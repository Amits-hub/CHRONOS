"""CHRONOS Phase 4 — FastAPI temporal query service."""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from api.deps import get_db, get_query_engine
from api.schemas import (
    AnswerRequest,
    AnswerResponse,
    AsOfResponse,
    ClauseOut,
    HealthResponse,
    LLMStatusResponse,
    SearchRequest,
    SearchResponse,
    TimelineEdgeOut,
    TimelineResponse,
    TimelineVersionOut,
)
from core.answer import answer_question
from core.answer_retrieval import make_retriever
from core.git_corpus import normalize_title
from core.llm import get_llm_provider
from core.query import ClauseHit, TemporalQueryEngine, normalize_clause_key_query
from db.models import Clause, Section

BENCHMARK_PATH = Path(__file__).resolve().parents[1] / "eval" / "eval_results.json"

app = FastAPI(
    title="CHRONOS",
    description="Bitemporal RAG API for versioned eCFR legal text",
    version="0.5.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _hit_out(h: ClauseHit) -> ClauseOut:
    return ClauseOut(
        id=h.id,
        clause_key=h.clause_key,
        title=h.title,
        section_number=h.section_number,
        reconstructed_path=h.reconstructed_path,
        normalized_text=h.normalized_text,
        text_hash=h.text_hash,
        valid_from=h.valid_from,
        valid_to=h.valid_to,
        is_active=h.is_active,
        score=h.score,
        match_mode=h.match_mode,
        transaction_time=getattr(h, "transaction_time", None),
    )


# --------------------------------------------------------------------- health


@app.get("/api/v1/health", response_model=HealthResponse)
def health(session: Session = Depends(get_db)) -> HealthResponse:
    try:
        session.execute(text("SELECT 1"))
        count = session.scalar(select(func.count()).select_from(Clause))
        return HealthResponse(
            status="ok",
            database="up",
            clause_count=int(count or 0),
        )
    except Exception as exc:  # noqa: BLE001
        return HealthResponse(
            status="degraded",
            database="down",
            detail=str(exc),
        )


# ---------------------------------------------------------------- temporal API


@app.get("/api/v1/clauses/as-of", response_model=AsOfResponse)
def clauses_as_of(
    as_of: date = Query(..., description="Point-in-time date YYYY-MM-DD"),
    section: str = Query(..., description="CFR section number, e.g. 12.1"),
    title: str = Query("01", description="CFR title number"),
    path: str | None = Query(None, description="Optional reconstructed path filter"),
    session: Session = Depends(get_db),
) -> AsOfResponse:
    engine = get_query_engine(session)
    title_n = normalize_title(title)
    hits = engine.clauses_as_of(as_of, title=title_n, section=section, path=path)
    return AsOfResponse(
        as_of=as_of,
        title=title_n,
        section=section,
        count=len(hits),
        clauses=[_hit_out(h) for h in hits],
    )


@app.get("/api/v1/clauses/timeline", response_model=TimelineResponse)
def clause_timeline(
    clause_key: str = Query(
        ...,
        description="Canonical or friendly key, e.g. 01:12.1:a::1",
    ),
    session: Session = Depends(get_db),
) -> TimelineResponse:
    engine = get_query_engine(session)
    try:
        key = normalize_clause_key_query(clause_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    events = engine.timeline(clause_key=key)
    if not events:
        raise HTTPException(status_code=404, detail=f"no timeline for {key}")

    versions: list[TimelineVersionOut] = []
    for ev in events:
        versions.append(
            TimelineVersionOut(
                clause=_hit_out(ev.clause),
                inbound=[
                    TimelineEdgeOut(
                        transition_type=e.transition_type.value,
                        commit_sha=e.commit_sha,
                        confidence_score=e.confidence_score,
                        source_clause_id=e.source_clause_id,
                        target_clause_id=e.target_clause_id,
                        effective_date=e.effective_date,
                    )
                    for e in ev.inbound
                ],
                outbound=[
                    TimelineEdgeOut(
                        transition_type=e.transition_type.value,
                        commit_sha=e.commit_sha,
                        confidence_score=e.confidence_score,
                        source_clause_id=e.source_clause_id,
                        target_clause_id=e.target_clause_id,
                        effective_date=e.effective_date,
                    )
                    for e in ev.outbound
                ],
            )
        )
    return TimelineResponse(
        clause_key=key, version_count=len(versions), versions=versions
    )


# ------------------------------------------------------------------- search


@app.post("/api/v1/search", response_model=SearchResponse)
def hybrid_search(
    body: SearchRequest,
    session: Session = Depends(get_db),
) -> SearchResponse:
    engine = get_query_engine(session)
    title_n = normalize_title(body.title)
    hits = engine.hybrid_search(
        body.query,
        body.as_of,
        top_k=body.top_k,
        title=title_n,
        section=body.section,
        force_keyword=body.force_keyword,
    )
    modes = {h.match_mode for h in hits if h.match_mode}
    return SearchResponse(
        query=body.query,
        as_of=body.as_of,
        top_k=body.top_k,
        title=title_n,
        section=body.section,
        count=len(hits),
        hits=[_hit_out(h) for h in hits],
        metadata={
            "match_modes": sorted(m for m in modes if m),
            "force_keyword": body.force_keyword,
        },
    )


@app.post("/api/v1/search/baseline", response_model=SearchResponse)
def search_baseline(
    body: SearchRequest,
    session: Session = Depends(get_db),
) -> SearchResponse:
    """Standard non-temporal RAG search baseline (no valid_from/valid_to filter)."""
    title_n = normalize_title(body.title)
    engine = get_query_engine(session)
    hits: list[ClauseOut] = []

    # Attempt to reuse benchmark helper if available
    used_benchmark = False
    try:
        import eval.benchmark as eb

        for candidate in (
            "standard_search",
            "search_standard",
            "baseline_search",
            "run_standard_search",
        ):
            fn = getattr(eb, candidate, None)
            if fn and callable(fn):
                try:
                    raw = fn(
                        session,
                        body.query,
                        top_k=body.top_k,
                        title=title_n,
                        section=body.section,
                    )
                    hits = [_hit_out(h) if isinstance(h, ClauseHit) else h for h in raw]
                    used_benchmark = True
                    break
                except TypeError:
                    pass
    except Exception:  # noqa: BLE001
        pass

    if not used_benchmark:
        # Standard-RAG path: exact same ranking as hybrid_search, but WITHOUT temporal filter
        # 1. Vector search if embedder available and not force_keyword
        if (
            not body.force_keyword
            and hasattr(engine, "embedder")
            and engine.embedder is not None
        ):
            try:
                qvec = engine.embedder.embed_one(body.query)
                dist_col = Clause.embedding.cosine_distance(qvec).label("distance")
                stmt = (
                    select(Clause, Section, dist_col)
                    .join(Section, Clause.section_id == Section.id)
                    .where(
                        Section.title == title_n,
                        Clause.embedding.isnot(None),
                    )
                )
                if body.section:
                    stmt = stmt.where(Section.section_number == body.section)
                stmt = stmt.order_by(dist_col.asc()).limit(body.top_k)
                results = session.execute(stmt).all()
                for c, sec, dist in results:
                    score = max(0.0, 1.0 - float(dist)) if dist is not None else 0.0
                    hits.append(
                        ClauseOut(
                            id=c.id,
                            clause_key=c.clause_key,
                            title=sec.title,
                            section_number=sec.section_number,
                            reconstructed_path=c.reconstructed_path,
                            normalized_text=c.normalized_text,
                            text_hash=c.text_hash,
                            valid_from=c.valid_from,
                            valid_to=c.valid_to,
                            is_active=c.is_active,
                            score=round(score, 4),
                            match_mode="vector",
                            transaction_time=getattr(c, "transaction_time", None),
                        )
                    )
            except Exception:  # noqa: BLE001
                hits = []

        # 2. Fallback to keyword if no vector hits or force_keyword
        if not hits:
            kw_stmt = (
                select(Clause, Section)
                .join(Section, Clause.section_id == Section.id)
                .where(
                    Section.title == title_n,
                    Clause.normalized_text.ilike(f"%{body.query}%"),
                )
            )
            if body.section:
                kw_stmt = kw_stmt.where(Section.section_number == body.section)
            kw_stmt = kw_stmt.limit(body.top_k)
            kw_results = session.execute(kw_stmt).all()
            for item in kw_results:
                if isinstance(item, (tuple, list)) and len(item) >= 2:
                    c, sec = item[0], item[1]
                    t = sec.title
                    s = sec.section_number
                else:
                    c = item[0] if isinstance(item, (tuple, list)) else item
                    bits = c.clause_key.split(":")
                    t = bits[0] if bits else title_n
                    s = bits[1] if len(bits) > 1 else (body.section or "")
                hits.append(
                    ClauseOut(
                        id=c.id,
                        clause_key=c.clause_key,
                        title=t,
                        section_number=s,
                        reconstructed_path=c.reconstructed_path,
                        normalized_text=c.normalized_text,
                        text_hash=c.text_hash,
                        valid_from=c.valid_from,
                        valid_to=c.valid_to,
                        is_active=c.is_active,
                        score=1.0,
                        match_mode="keyword",
                        transaction_time=getattr(c, "transaction_time", None),
                    )
                )

    modes = {h.match_mode for h in hits if h.match_mode}
    return SearchResponse(
        query=body.query,
        as_of=body.as_of,
        top_k=body.top_k,
        title=title_n,
        section=body.section,
        count=len(hits),
        hits=hits,
        metadata={
            "match_modes": sorted(m for m in modes if m),
            "force_keyword": body.force_keyword,
            "baseline": True,
        },
    )


# ------------------------------------------------------------------ benchmark


@app.get("/api/v1/benchmark")
def get_benchmark() -> dict[str, Any]:
    """Return eval/eval_results.json or 404 with instruction to generate it."""
    if not BENCHMARK_PATH.is_file():
        raise HTTPException(
            status_code=404,
            detail=(
                "eval_results.json not found. Generate with: "
                "python -m eval.benchmark --top-k 5 --out eval/eval_results.json"
            ),
        )
    try:
        with open(BENCHMARK_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=500,
            detail=f"Failed to read eval_results.json: {exc}",
        ) from exc


# ------------------------------------------------------- M2: grounded answers


@app.post("/api/v1/answer", response_model=AnswerResponse)
def answer_endpoint(
    body: AnswerRequest,
    session: Session = Depends(get_db),
) -> AnswerResponse:
    retriever = make_retriever(session, body.mode)
    out = answer_question(
        question=body.question,
        as_of=body.as_of.isoformat(),
        mode=body.mode,
        top_k=body.top_k,
        retriever=retriever,
    )
    return AnswerResponse(**out)


@app.get("/api/v1/llm/status", response_model=LLMStatusResponse)
def llm_status_endpoint() -> LLMStatusResponse:
    try:
        p = get_llm_provider()
    except Exception as exc:  # noqa: BLE001
        return LLMStatusResponse(
            provider="none", model="none", reachable=False, error=str(exc)
        )

    info = LLMStatusResponse(
        provider=getattr(p, "provider_name", "unknown"),
        model=getattr(p, "model_name", "unknown"),
        reachable=True,
        cache_path=str(getattr(getattr(p, "cache", None), "cache_path", "") or "")
        or None,
    )

    if info.provider == "ollama":
        base = getattr(p, "base_url", "http://127.0.0.1:11434")
        try:
            t0 = time.perf_counter()
            r = httpx.get(f"{base}/api/tags", timeout=3.0)
            r.raise_for_status()
            info.ping_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            names = [m["name"] for m in r.json().get("models", [])]
            info.available_models = names
            info.model_loaded = info.model in names
        except Exception as exc:  # noqa: BLE001
            info.reachable = False
            info.error = f"Ollama not reachable at {base}: {exc}"

    return info