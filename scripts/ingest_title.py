"""CLI: ingest one CFR title (or section subset) into the bitemporal store.

Examples
--------
  python -m scripts.ingest_title --title 17 --dry-run
  python -m scripts.ingest_title --title 01 --section 12.1
  python -m scripts.ingest_title --title 17 --limit-commits 5
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from core.ingest import IngestEngine
from core.git_corpus import normalize_title, title_root
from db.session import get_session

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPO = ROOT / "corpus_ecfr"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="CHRONOS Phase 2 — historical title ingestion",
    )
    p.add_argument(
        "--title",
        required=True,
        help="CFR title number (e.g. 01, 17, 34)",
    )
    p.add_argument(
        "--repo",
        type=Path,
        default=DEFAULT_REPO,
        help=f"Path to corpus_ecfr clone (default: {DEFAULT_REPO})",
    )
    p.add_argument(
        "--section",
        action="append",
        default=[],
        help="Limit to section number(s); repeatable (e.g. --section 12.1)",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Traverse and classify without writing to Postgres",
    )
    p.add_argument(
        "--limit-commits",
        type=int,
        default=None,
        help="Stop after N commits that touch matching files",
    )
    p.add_argument(
        "--scan-limit",
        type=int,
        default=None,
        help="Cap how many release commits are listed from git",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    title = normalize_title(args.title)
    repo = args.repo
    if not repo.is_dir():
        print(f"error: corpus repo not found: {repo}", file=sys.stderr)
        return 2

    try:
        root = title_root(title, repo)
    except KeyError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    section_filter = set(args.section) if args.section else None
    print(
        f"CHRONOS ingest title={title} root={root} dry_run={args.dry_run} "
        f"sections={sorted(section_filter) if section_filter else 'ALL'}",
        flush=True,
    )

    session = None
    if not args.dry_run:
        session = get_session()

    try:
        engine = IngestEngine(repo, session=session, dry_run=args.dry_run)
        stats = engine.ingest_title(
            title,
            section_filter=section_filter,
            limit_commits=args.limit_commits,
            commit_limit_scan=args.scan_limit,
        )
    finally:
        if session is not None:
            session.close()

    summary = {
        "commits": stats.commits,
        "files_seen": stats.files_seen,
        "sections_touched": stats.sections_touched,
        "clauses_inserted": stats.clauses_inserted,
        "clauses_closed": stats.clauses_closed,
        "lineage_rows": stats.lineage_rows,
        "transitions": stats.transitions,
        "skipped_blobs": stats.skipped_blobs,
        "errors": stats.errors[:20],
        "error_count": len(stats.errors),
    }
    print(json.dumps(summary, indent=2), flush=True)
    return 1 if stats.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
