"""Benchmark: CHRONOS bitemporal retrieval vs non-temporal baselines.

Methods
-------
* chronos       validity predicate applied BEFORE ranking.
* standard      no temporal handling (ranks over every stored version).
* post_filter   rank first, then drop out-of-window hits (loses recall).
* soft_rerank   TempRALM-style soft time-aware re-scoring (no hard guarantee).

Metrics (averaged over the cases where they are defined)
--------------------------------------------------------
* leakage_rate        fraction of returned hits NOT in force on as_of.
* hit_at_k            1 if a correct, in-force version is in the top-k.
* reciprocal_rank     1/rank of the first correct in-force version (MRR).
* wrong_era_rate      fraction of hits that are known wrong-era versions.
* key_precision_at_k  legacy key-only precision (kept for continuity).
* latency_ms          wall-clock time per query.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

from sqlalchemy import cast, func, or_, select, text
from sqlalchemy.orm import Session
from sqlalchemy.types import Float

from core.embeddings import HashingEmbeddingProvider, get_default_embedder
from core.git_corpus import normalize_title
from core.ingest import as_valid_ts
from core.query import ClauseHit, TemporalQueryEngine, _clause_to_hit
from db.models import Clause, Section
from db.session import get_session
from eval.cases import EVAL_CASES, EvalCase

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "eval" / "eval_results.json"
METRICS = (
    "leakage_rate",
    "hit_at_k",
    "reciprocal_rank",
    "valid_hits_returned",
    "wrong_era_rate",
    "key_precision_at_k",
    "latency_ms",
)


@dataclass
class CaseScore:
    case_id: str
    as_of: str
    query: str
    chronos_hits: int
    standard_hits: int
    chronos_hallucination_rate: float
    standard_hallucination_rate: float
    chronos_precision_at_k: float
    standard_precision_at_k: float
    chronos_keys: list[str] = field(default_factory=list)
    standard_keys: list[str] = field(default_factory=list)
    results: dict[str, dict] = field(default_factory=dict)


@dataclass
class BenchmarkReport:
    generated_at: str
    top_k: int
    case_count: int
    chronos_avg_hallucination_rate: float
    standard_avg_hallucination_rate: float
    chronos_avg_precision_at_k: float
    standard_avg_precision_at_k: float
    cases: list[CaseScore]
    mode: str = "keyword"
    embedder: str = ""
    methods: dict[str, dict] = field(default_factory=dict)


# ------------------------------------------------------------------ validity / legacy metrics


def is_temporally_valid(hit: ClauseHit, as_of: date) -> bool:
    """Half-open validity: valid_from <= as_of < valid_to (or open-ended)."""
    ts = as_valid_ts(as_of)
    if hit.valid_from > ts:
        return False
    if hit.valid_to is not None and hit.valid_to <= ts:
        return False
    return True


def hallucination_rate(hits: Iterable[ClauseHit], as_of: date) -> float:
    rows = list(hits)
    if not rows:
        return 0.0
    bad = sum(1 for h in rows if not is_temporally_valid(h, as_of))
    return bad / len(rows)


def precision_at_k(hits: list[ClauseHit], relevant: frozenset[str], *, k: int) -> float:
    """Legacy key-only precision (does not distinguish versions of a clause)."""
    top = hits[:k]
    if not relevant:
        return 1.0 if not top else 0.0
    if not top:
        return 0.0
    return sum(1 for h in top if h.clause_key in relevant) / len(top)


# ------------------------------------------------------------------ version-aware metrics


def _ids(case: EvalCase, name: str) -> frozenset[str]:
    return getattr(case, name, frozenset())


def has_target(case: EvalCase) -> bool:
    return bool(case.relevant_keys or _ids(case, "relevant_ids"))


def is_relevant(hit: ClauseHit, case: EvalCase) -> bool:
    """Right clause AND in force on as_of (AND right era text / version id)."""
    if not is_temporally_valid(hit, case.as_of):
        return False
    rel_ids = _ids(case, "relevant_ids")
    if rel_ids:
        return str(hit.id) in rel_ids
    if hit.clause_key not in case.relevant_keys:
        return False
    if case.must_contain and case.must_contain.lower() not in hit.normalized_text.lower():
        return False
    return True


def hit_at_k(hits: list[ClauseHit], case: EvalCase, k: int) -> float | None:
    if not has_target(case):
        return None
    return 1.0 if any(is_relevant(h, case) for h in hits[:k]) else 0.0


def reciprocal_rank(hits: list[ClauseHit], case: EvalCase, k: int) -> float | None:
    if not has_target(case):
        return None
    for i, h in enumerate(hits[:k], start=1):
        if is_relevant(h, case):
            return 1.0 / i
    return 0.0


def wrong_era_rate(hits: list[ClauseHit], case: EvalCase) -> float | None:
    needle = (case.must_not_contain or "").lower()
    forbidden = _ids(case, "forbidden_ids")
    if not needle and not forbidden:
        return None
    if not hits:
        return 0.0
    bad = sum(
        1
        for h in hits
        if (needle and needle in h.normalized_text.lower()) or str(h.id) in forbidden
    )
    return bad / len(hits)


def _avg(values: Iterable[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None


# ------------------------------------------------------------------ searchers


def standard_rag_search(
    session: Session,
    query_text: str,
    *,
    top_k: int,
    title: str | None = None,
    section: str | None = None,
) -> list[ClauseHit]:
    """Non-temporal keyword baseline: rank over *all* clause versions."""
    tokens = [t for t in re.findall(r"[A-Za-z0-9]+", query_text) if len(t) > 1]
    if not tokens:
        tokens = [query_text]
    rank = func.ts_rank(
        func.to_tsvector("english", Clause.normalized_text),
        func.plainto_tsquery("english", query_text),
    )
    ilike_preds = [Clause.normalized_text.ilike(f"%{tok}%") for tok in tokens[:8]]
    stmt = (
        select(Clause, Section.title, Section.section_number, rank.label("score"))
        .join(Section, Clause.section_id == Section.id)
        .where(or_(*ilike_preds))
    )
    if title is not None:
        stmt = stmt.where(Section.title == normalize_title(title))
    if section is not None:
        stmt = stmt.where(Section.section_number == section)
    stmt = stmt.order_by(rank.desc(), Clause.valid_from.desc()).limit(top_k)
    return [
        _clause_to_hit(
            row,
            title=t,
            section_number=sec,
            score=float(score) if score is not None else 0.0,
            match_mode="standard_keyword",
        )
        for row, t, sec, score in session.execute(stmt).all()
    ]


def standard_vector_search(
    session: Session,
    embedder,
    query_text: str,
    *,
    top_k: int,
    title: str | None = None,
    section: str | None = None,
) -> list[ClauseHit]:
    """Non-temporal vector baseline: cosine over every stored version."""
    qvec = embedder.embed_one(query_text)
    distance = Clause.embedding.cosine_distance(qvec)
    score = (cast(1, Float) - distance).label("score")
    stmt = (
        select(Clause, Section.title, Section.section_number, score)
        .join(Section, Clause.section_id == Section.id)
        .where(Clause.embedding.is_not(None))
    )
    if title is not None:
        stmt = stmt.where(Section.title == normalize_title(title))
    if section is not None:
        stmt = stmt.where(Section.section_number == section)
    stmt = stmt.order_by(distance.asc()).limit(top_k)
    return [
        _clause_to_hit(
            row,
            title=t,
            section_number=sec,
            score=float(s) if s is not None else None,
            match_mode="standard_vector",
        )
        for row, t, sec, s in session.execute(stmt).all()
    ]


def soft_temporal_rerank(
    hits: list[ClauseHit],
    as_of: date,
    *,
    k: int,
    tau_days: float = 365.0,
    alpha: float = 0.5,
) -> list[ClauseHit]:
    """TempRALM-style soft re-scoring: blend similarity with temporal proximity."""
    if not hits:
        return []
    ts = as_valid_ts(as_of)
    max_sim = max(0.0001, max((h.score or 0.0) for h in hits))

    def combined(h: ClauseHit) -> float:
        sim = (h.score or 0.0) / max_sim
        gap = abs((ts - h.valid_from).total_seconds()) / 86400.0
        return (1 - alpha) * sim + alpha * math.exp(-gap / tau_days)

    return sorted(hits, key=combined, reverse=True)[:k]


Searcher = Callable[[EvalCase, int], list[ClauseHit]]


def build_searchers(
    session: Session, engine: TemporalQueryEngine, embedder, mode: str
) -> dict[str, Searcher]:
    def base(case: EvalCase, n: int) -> list[ClauseHit]:
        if mode == "vector":
            return standard_vector_search(
                session,
                embedder,
                case.query,
                top_k=n,
                title=case.title,
                section=case.section,
            )
        return standard_rag_search(
            session, case.query, top_k=n, title=case.title, section=case.section
        )

    def chronos(case: EvalCase, k: int) -> list[ClauseHit]:
        return engine.hybrid_search(
            case.query,
            case.as_of,
            top_k=k,
            title=case.title,
            section=case.section,
            force_keyword=(mode == "keyword"),
        )

    return {
        "chronos": chronos,
        "standard": lambda case, k: base(case, k),
        "post_filter": lambda case, k: [
            h for h in base(case, k) if is_temporally_valid(h, case.as_of)
        ],
        "soft_rerank": lambda case, k: soft_temporal_rerank(
            base(case, k * 4), case.as_of, k=k
        ),
    }


# ------------------------------------------------------------------ scoring


def _summarize(hits: list[ClauseHit], case: EvalCase, k: int, ms: float) -> dict:
    return {
        "hits": len(hits),
        "leakage_rate": hallucination_rate(hits, case.as_of),
        "hit_at_k": hit_at_k(hits, case, k),
        "reciprocal_rank": reciprocal_rank(hits, case, k),
        "valid_hits_returned": float(
            sum(1 for h in hits if is_temporally_valid(h, case.as_of))
        ),
        "wrong_era_rate": wrong_era_rate(hits, case),
        "key_precision_at_k": precision_at_k(hits, case.relevant_keys, k=k),
        "latency_ms": round(ms, 2),
        "clause_keys": [h.clause_key for h in hits],
        "valid_on_as_of": [is_temporally_valid(h, case.as_of) for h in hits],
    }


def score_case(
    searchers: dict[str, Searcher], case: EvalCase, *, top_k: int
) -> CaseScore:
    results: dict[str, dict] = {}
    for name, fn in searchers.items():
        t0 = time.perf_counter()
        hits = fn(case, top_k)
        ms = (time.perf_counter() - t0) * 1000.0
        results[name] = _summarize(hits, case, top_k, ms)
    c, s = results["chronos"], results["standard"]
    return CaseScore(
        case_id=case.id,
        as_of=case.as_of.isoformat(),
        query=case.query,
        chronos_hits=c["hits"],
        standard_hits=s["hits"],
        chronos_hallucination_rate=c["leakage_rate"],
        standard_hallucination_rate=s["leakage_rate"],
        chronos_precision_at_k=c["key_precision_at_k"],
        standard_precision_at_k=s["key_precision_at_k"],
        chronos_keys=c["clause_keys"],
        standard_keys=s["clause_keys"],
        results=results,
    )


def run_benchmark(
    session: Session,
    *,
    top_k: int = 5,
    cases: list[EvalCase] | None = None,
    mode: str = "keyword",
) -> BenchmarkReport:
    if mode not in {"keyword", "vector"}:
        raise ValueError("mode must be 'keyword' or 'vector'")
    embedder = HashingEmbeddingProvider() if mode == "keyword" else get_default_embedder()
    if mode == "vector":
        if isinstance(embedder, HashingEmbeddingProvider):
            raise RuntimeError(
                "vector mode requires a real embedding model, but the default "
                "embedder fell back to hashing; check sentence-transformers"
            )
        embedder.embed_one("warm up")  # keep model load time out of latency
    engine = TemporalQueryEngine(session, embedder=embedder)
    searchers = build_searchers(session, engine, embedder, mode)
    scored = [score_case(searchers, c, top_k=top_k) for c in (cases or EVAL_CASES)]
    n = len(scored) or 1
    names = list(scored[0].results) if scored else []
    methods = {
        name: {f"avg_{m}": _avg(s.results[name][m] for s in scored) for m in METRICS}
        for name in names
    }
    return BenchmarkReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        top_k=top_k,
        case_count=len(scored),
        chronos_avg_hallucination_rate=sum(s.chronos_hallucination_rate for s in scored) / n,
        standard_avg_hallucination_rate=sum(s.standard_hallucination_rate for s in scored) / n,
        chronos_avg_precision_at_k=sum(s.chronos_precision_at_k for s in scored) / n,
        standard_avg_precision_at_k=sum(s.standard_precision_at_k for s in scored) / n,
        cases=scored,
        mode=mode,
        embedder=type(embedder).__name__,
        methods=methods,
    )


def report_to_dict(report: BenchmarkReport) -> dict:
    return {
        "generated_at": report.generated_at,
        "top_k": report.top_k,
        "mode": report.mode,
        "embedder": report.embedder,
        "case_count": report.case_count,
        "summary": {
            "chronos_avg_hallucination_rate": report.chronos_avg_hallucination_rate,
            "standard_avg_hallucination_rate": report.standard_avg_hallucination_rate,
            "chronos_avg_precision_at_k": report.chronos_avg_precision_at_k,
            "standard_avg_precision_at_k": report.standard_avg_precision_at_k,
        },
        "methods": report.methods,
        "cases": [asdict(c) for c in report.cases],
    }


# ------------------------------------------------------------------ CLI


def _fmt(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.2%}"


def print_table(report: BenchmarkReport) -> None:
    names = list(report.methods)
    print(
        f"\nmode={report.mode} embedder={report.embedder} "
        f"cases={report.case_count} k={report.top_k}"
    )
    for key, title in (
        ("leakage_rate", "Temporal leakage (lower is better)"),
        ("hit_at_k", "Hit@k of correct in-force version (higher is better)"),
        ("reciprocal_rank", "MRR (higher is better)"),
        ("wrong_era_rate", "Wrong-era exposure (lower is better)"),
    ):
        print(f"\n{title}")
        print(f"{'case':<34}" + "".join(f"{n:>13}" for n in names))
        print("-" * (34 + 13 * len(names)))
        if report.case_count <= 12:
            for c in report.cases:
                print(
                    f"{c.case_id[:33]:<34}"
                    + "".join(f"{_fmt(c.results[n][key]):>13}" for n in names)
                )
        print(
            f"{'AVERAGE':<34}"
            + "".join(f"{_fmt(report.methods[n]['avg_' + key]):>13}" for n in names)
        )
    print("\nMean latency (ms): " + ", ".join(
        f"{n}={report.methods[n]['avg_latency_ms']:.1f}" for n in names
    ))
    print("\nMean in-force hits returned (of k): " + ", ".join(
        f"{n}={report.methods[n]['avg_valid_hits_returned']:.2f}" for n in names
    ))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="CHRONOS vs non-temporal baselines")
    p.add_argument("--top-k", type=int, default=5)
    p.add_argument("--mode", choices=["keyword", "vector"], default="keyword")
    p.add_argument("--cases", choices=["hand", "generated", "both"], default="hand")
    p.add_argument("--max-generated", type=int, default=60)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = p.parse_args(argv)

    session = get_session()
    try:
        n = session.execute(
            text(
                "SELECT COUNT(*) FROM clauses c JOIN sections s ON s.id = c.section_id "
                "WHERE s.title='01' AND s.section_number='12.1'"
            )
        ).scalar()
        if int(n or 0) < 5:
            print(
                "error: Title 01 12.1 not ingested; run "
                "`python -m scripts.ingest_title --title 01 --section 12.1`",
                file=sys.stderr,
            )
            return 2
        if args.mode == "vector":
            ne = session.execute(
                text("SELECT COUNT(*) FROM clauses WHERE embedding IS NOT NULL")
            ).scalar()
            if not int(ne or 0):
                print(
                    "error: no embeddings stored; run "
                    "`python -m scripts.query_chronos --embed --title 01 --section 12.1`",
                    file=sys.stderr,
                )
                return 2

        cases = list(EVAL_CASES)
        if args.cases in ("generated", "both"):
            from eval.generate_cases import generate_cases

            gen = generate_cases(session, max_cases=args.max_generated)
            cases = gen if args.cases == "generated" else cases + gen
        report = run_benchmark(session, top_k=args.top_k, cases=cases, mode=args.mode)
    finally:
        session.close()

    print_table(report)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report_to_dict(report), indent=2), encoding="utf-8")
    print(f"\nWrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())