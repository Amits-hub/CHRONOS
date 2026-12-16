"""CLI: point-in-time lookup, hybrid search, and clause timelines.

Examples
--------
  python -m scripts.query_chronos --section 12.1 --as-of 2021-05-01
  python -m scripts.query_chronos --search "recordkeeping requirements" --as-of 2020-01-01 --top-k 5
  python -m scripts.query_chronos --timeline "title01/sec12.1/para(a)"
  python -m scripts.query_chronos --embed --title 01 --section 12.1
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from core.embeddings import HashingEmbeddingProvider, get_default_embedder
from core.git_corpus import normalize_title
from core.query import TemporalQueryEngine, normalize_clause_key_query
from db.session import get_session

ROOT = Path(__file__).resolve().parents[1]


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="CHRONOS Phase 3 — temporal point-in-time query & hybrid search",
    )
    p.add_argument("--title", default="01", help="CFR title number (default: 01)")
    p.add_argument("--section", default=None, help="Section number filter (e.g. 12.1)")
    p.add_argument(
        "--as-of",
        type=_parse_date,
        default=None,
        help="Point-in-time date YYYY-MM-DD (required for --section / --search)",
    )
    p.add_argument(
        "--search",
        default=None,
        help="Hybrid vector/keyword search query text",
    )
    p.add_argument("--top-k", type=int, default=5, help="Hybrid search result count")
    p.add_argument(
        "--timeline",
        default=None,
        help="Clause key (canonical or friendly) for version timeline",
    )
    p.add_argument(
        "--path",
        default=None,
        help="Optional reconstructed path filter for as-of section lookup",
    )
    p.add_argument(
        "--embed",
        action="store_true",
        help="Backfill clause embeddings for the title/section scope then exit",
    )
    p.add_argument(
        "--hash-embedder",
        action="store_true",
        help="Use deterministic hashing embedder instead of sentence-transformers",
    )
    p.add_argument(
        "--force-keyword",
        action="store_true",
        help="Skip vector search even if embeddings exist",
    )
    return p


def _hit_dict(h) -> dict:
    return {
        "clause_key": h.clause_key,
        "path": h.reconstructed_path,
        "title": h.title,
        "section": h.section_number,
        "valid_from": h.valid_from.date().isoformat() if h.valid_from else None,
        "valid_to": h.valid_to.date().isoformat() if h.valid_to else None,
        "is_active": h.is_active,
        "score": h.score,
        "match_mode": h.match_mode,
        "text": h.normalized_text[:240],
    }


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    title = normalize_title(args.title)

    if not args.embed and not args.timeline and args.as_of is None:
        print("error: --as-of is required unless using --timeline or --embed", file=sys.stderr)
        return 2
    if not args.embed and not args.timeline and not args.search and not args.section:
        print(
            "error: provide --section, --search, --timeline, or --embed",
            file=sys.stderr,
        )
        return 2

    embedder = (
        HashingEmbeddingProvider()
        if args.hash_embedder
        else get_default_embedder(prefer_semantic=True)
    )
    session = get_session()
    try:
        engine = TemporalQueryEngine(session, embedder=embedder)

        if args.embed:
            n = engine.backfill_embeddings(title=title, section=args.section)
            print(json.dumps({"embedded": n, "title": title, "section": args.section}))
            return 0

        if args.timeline:
            key = normalize_clause_key_query(args.timeline)
            events = engine.timeline(clause_key=key)
            payload = []
            for ev in events:
                payload.append(
                    {
                        "clause_key": ev.clause.clause_key,
                        "clause_id": str(ev.clause.id),
                        "valid_from": ev.clause.valid_from.date().isoformat(),
                        "valid_to": (
                            ev.clause.valid_to.date().isoformat()
                            if ev.clause.valid_to
                            else None
                        ),
                        "is_active": ev.clause.is_active,
                        "inbound": [
                            {
                                "type": e.transition_type.value,
                                "commit": e.commit_sha[:8],
                                "confidence": e.confidence_score,
                                "effective": e.effective_date.isoformat()
                                if e.effective_date
                                else None,
                            }
                            for e in ev.inbound
                        ],
                        "outbound": [
                            {
                                "type": e.transition_type.value,
                                "commit": e.commit_sha[:8],
                                "confidence": e.confidence_score,
                            }
                            for e in ev.outbound
                        ],
                        "text": ev.clause.normalized_text[:200],
                    }
                )
            print(json.dumps({"clause_key": key, "versions": payload}, indent=2))
            return 0

        assert args.as_of is not None
        if args.search:
            hits = engine.hybrid_search(
                args.search,
                args.as_of,
                top_k=args.top_k,
                title=title,
                section=args.section,
                force_keyword=args.force_keyword,
            )
            print(
                json.dumps(
                    {
                        "mode": "hybrid_search",
                        "as_of": args.as_of.isoformat(),
                        "query": args.search,
                        "count": len(hits),
                        "hits": [_hit_dict(h) for h in hits],
                    },
                    indent=2,
                )
            )
            return 0

        hits = engine.clauses_as_of(
            args.as_of,
            title=title,
            section=args.section,
            path=args.path,
        )
        print(
            json.dumps(
                {
                    "mode": "as_of",
                    "as_of": args.as_of.isoformat(),
                    "title": title,
                    "section": args.section,
                    "count": len(hits),
                    "clauses": [_hit_dict(h) for h in hits],
                },
                indent=2,
            )
        )
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
