"""Phase 2: lineage resolver + historical ingest (dry-run)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from core.git_corpus import (
    list_release_commits,
    normalize_title,
    section_number_from_path,
    show_blob,
)
from core.ingest import IngestEngine, parse_section_units
from core.lineage import ClauseUnit, resolve_transitions, soft_similarity
from core.normalizer import normalize_text, soft_normalize, text_hash
from db.models import TransitionType

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "corpus_ecfr"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _unit(path: str, text: str, scope: str = "") -> ClauseUnit:
    norm = normalize_text(text)
    return ClauseUnit(
        scope=scope,
        path=path,
        raw_tok=f"({path.split('.')[-1]})",
        raw_text=text,
        normalized_text=norm,
        text_hash=text_hash(norm, already_normalized=True),
        soft_text=soft_normalize(norm),
        depth=path.count(".") + 1,
        is_ambiguous=False,
    )


def test_lineage_exact_cosmetic_substantive():
    body = (
        "Requests for subscriptions to the Federal Register may be made as follows "
        "and include additional clarifying language for length."
    )
    old = {("", "b"): _unit("b", body)}
    # EXACT
    new_exact = {("", "b"): _unit("b", body)}
    kinds = {t.transition_type for t in resolve_transitions(old, new_exact)}
    assert kinds == {TransitionType.EXACT}

    # COSMETIC — punctuation / case only
    cosmetic_text = body.replace("Federal Register", "federal register!")
    new_cos = {("", "b"): _unit("b", cosmetic_text)}
    tr = resolve_transitions(old, new_cos)
    assert [t.transition_type for t in tr] == [TransitionType.COSMETIC]

    # SUBSTANTIVE
    new_sub = {
        ("", "b"): _unit(
            "b",
            "Entirely different regulatory obligations apply to subscription requests "
            "submitted by members of Congress and agency officers.",
        )
    }
    tr = resolve_transitions(old, new_sub)
    assert tr[0].transition_type == TransitionType.SUBSTANTIVE_EDIT
    assert 0.0 <= tr[0].confidence < 1.0


def test_lineage_renumber_add_delete():
    long_body = (
        "You must describe the records that you seek in enough detail to enable "
        "agency personnel to locate them with a reasonable amount of effort "
        "including dates titles authors and recipients whenever possible."
    )
    old = {
        ("", "b"): _unit("b", long_body),
        ("", "c"): _unit("c", "Short survivor clause remains here."),
    }
    new = {
        ("", "d"): _unit("d", long_body),  # renumber b→d
        ("", "c"): _unit("c", "Short survivor clause remains here."),
        ("", "e"): _unit("e", "Brand new enumerated obligation appears."),
    }
    # drop nothing else → c exact, b→d renumber, e add
    tr = resolve_transitions(old, new)
    by_type = {}
    for t in tr:
        by_type.setdefault(t.transition_type, []).append(t)
    assert TransitionType.RENUMBER in by_type
    assert by_type[TransitionType.RENUMBER][0].source_keys == [("", "b")]
    assert by_type[TransitionType.RENUMBER][0].target_keys == [("", "d")]
    assert TransitionType.ADD in by_type
    assert TransitionType.EXACT in by_type


def test_soft_similarity_bounds():
    assert soft_similarity("alpha beta gamma", "alpha beta gamma") == 1.0
    assert soft_similarity("", "x") == 0.0


def test_parse_section_units_from_fixture():
    text = (FIXTURES / "section-304.3.md").read_text(encoding="utf-8")
    units = parse_section_units(text, title="01", section_number="304.3")
    assert ("", "b.1") in units
    assert units[("", "b.1")].text_hash


def test_section_number_from_path():
    assert (
        section_number_from_path(
            "ecfr/title-01-General-Provisions/part-12/section-12.1.md"
        )
        == "12.1"
    )
    assert section_number_from_path("ecfr/title-34/section-105.12-105.19.md") == (
        "105.12-105.19"
    )


@pytest.mark.skipif(not CORPUS.is_dir(), reason="corpus_ecfr missing")
def test_dry_run_ingest_title_01_section_12_1():
    """Title 01 has only 8 commits — safe bounded smoke ingest."""
    commits = list_release_commits(CORPUS, "01")
    assert len(commits) == 8
    assert normalize_title("1") == "01"

    engine = IngestEngine(CORPUS, dry_run=True)
    stats = engine.ingest_title(
        "01",
        section_filter={"12.1"},
    )
    assert stats.commits >= 1
    assert stats.clauses_inserted >= 1
    assert stats.transitions.get("ADD", 0) >= 1
    assert not stats.errors

    # Active in-memory clauses remain for the section
    assert engine._sections[("01", "12.1")]
    sid = engine._sections[("01", "12.1")]
    assert engine._active[sid]


@pytest.mark.skipif(not CORPUS.is_dir(), reason="corpus_ecfr missing")
def test_show_blob_targeted_not_batch():
    """Smoke: targeted git show works for a known title-01 HEAD path."""
    from core.git_corpus import run_git

    root = "ecfr/title-01-General-Provisions"
    files = [
        ln
        for ln in run_git(CORPUS, "ls-tree", "-r", "--name-only", "HEAD", "--", root).splitlines()
        if ln.endswith("section-12.1.md")
    ]
    assert files
    head = run_git(CORPUS, "rev-parse", "HEAD").strip()
    blob = show_blob(CORPUS, head, files[0])
    assert blob is not None
    assert "§ 12.1" in blob or "12.1" in blob
