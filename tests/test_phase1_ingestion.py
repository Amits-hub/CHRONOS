"""Phase 1 verification: normalizer, parser, temporal helpers."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from core.normalizer import normalize_text, text_hash
from core.parser import make_clause_key, parse_section
from core.temporal import parse_release_subject, release_date_from_commit

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
CORPUS = ROOT / "corpus_ecfr"
SECTION_1_3 = (
    CORPUS
    / "ecfr"
    / "title-17-Commodity-Securities-Exchanges"
    / "chapter-I-Commodity-Futures-Trading-Commission"
    / "part-1-General-Regulations-Under-Commodity-Exchange-Act"
    / "subjectgroup-ECFR893b3e8e94c8047-Definitions"
    / "section-1.3.md"
)


def test_normalizer_zero_churn_section_12_1():
    """Trailing-space / CRLF / amendment-link noise must not change the hash."""
    raw = (FIXTURES / "section-12.1.md").read_text(encoding="utf-8")
    baseline = normalize_text(raw)
    baseline_hash = text_hash(baseline, already_normalized=True)

    # Phase 0 B5 worked example: trailing space after clause (b) prose.
    with_trailing = raw.replace(
        "may be made as follows:",
        "may be made as follows: ",
    )
    assert with_trailing != raw

    # CRLF + editorial note churn (also a Phase 0 false-invalidation source).
    noisy = with_trailing.replace("\n", "\r\n")
    if not noisy.endswith("\r\n"):
        noisy += "\r\n"
    noisy += "\r\n\\[Link to an amendment published at 90 FR 12345, Jan. 1, 2025\\]\r\n"

    assert normalize_text(with_trailing) == baseline
    assert normalize_text(noisy) == baseline
    assert text_hash(noisy) == baseline_hash
    # Idempotent
    assert normalize_text(baseline) == baseline


def test_inline_split_section_304_3_b1():
    """Mid-line ``(b) *Caption.* (1)`` must yield path b.1 / chain (b)(1) semantics."""
    text = (FIXTURES / "section-304.3.md").read_text(encoding="utf-8")
    result = parse_section(text, defs_scope=False)

    assert result.section_number == "304.3"
    paths = {c.path for c in result.clauses}
    assert "b.1" in paths

    b1 = next(c for c in result.clauses if c.path == "b.1")
    assert b1.raw_tok == "(1)"
    assert b1.text.lstrip().startswith("You must describe the records")
    assert b1.depth == 2

    # Parent caption clause retained after mid-line split.
    b = next(c for c in result.clauses if c.path == "b" and c.raw_tok == "(b)")
    assert "*Description of records sought.*" in b.text


def test_depth_stabilization_section_1_3():
    """defs_scope=True keeps Title-17 definitions max depth ≤ 8 (Phase 0 A3)."""
    assert SECTION_1_3.is_file(), f"missing corpus fixture: {SECTION_1_3}"
    text = SECTION_1_3.read_text(encoding="utf-8")

    with_scope = parse_section(text, defs_scope=True)
    depths = [c.depth for c in with_scope.clauses if c.kind == "clause" and c.path]
    assert depths, "expected enumerated clauses"
    assert max(depths) <= 8

    # Without the semantic reset the same file over-nests (Phase 0: depth 28).
    without = parse_section(text, defs_scope=False)
    depths_off = [c.depth for c in without.clauses if c.kind == "clause" and c.path]
    assert max(depths_off) > 8


def test_release_date_commit_1ed71eca():
    """Commit 1ed71eca subject is release: 2017-10-20 (never git author date)."""
    assert CORPUS.is_dir(), "corpus_ecfr/ required for temporal test"
    assert parse_release_subject("release: 2017-10-20") == date(2017, 10, 20)
    with pytest.raises(ValueError):
        parse_release_subject("Release notes for 2017-10-20")

    got = release_date_from_commit(CORPUS, "1ed71eca")
    assert got == date(2017, 10, 20)


def test_make_clause_key_format():
    key = make_clause_key("17", "1.3", "a.1", "Agricultural commodity", defs_scope=True)
    assert key == "17:1.3:a.1:Agricultural commodity:1"
