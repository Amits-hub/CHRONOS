"""Clause-level transition classification between consecutive section versions.

Implements Phase 0 B5 / C7 buckets against normalized clause units:
EXACT, COSMETIC, SUBSTANTIVE_EDIT, RENUMBER, SPLIT, MERGE, ADD, DELETE.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from db.models import TransitionType

# Word-shingle width / coverage thresholds from spike/10_clause_events.py
SHINGLE_K = 6
MIN_WORDS_STRUCTURAL = 12
SPLIT_MERGE_COVERAGE = 0.80


@dataclass(frozen=True)
class ClauseUnit:
    """One enumerable clause snapshot used for diffing."""

    scope: str
    path: str
    raw_tok: str
    raw_text: str
    normalized_text: str
    text_hash: str
    soft_text: str
    depth: int
    is_ambiguous: bool

    @property
    def local_key(self) -> tuple[str, str]:
        return (self.scope, self.path)


@dataclass
class Transition:
    transition_type: TransitionType
    source_keys: list[tuple[str, str]] = field(default_factory=list)
    target_keys: list[tuple[str, str]] = field(default_factory=list)
    confidence: float = 1.0


def word_shingles(soft_text: str, k: int = SHINGLE_K) -> set[str]:
    words = soft_text.split()
    if not words:
        return set()
    if len(words) < k:
        return {" ".join(words)}
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def soft_similarity(a: str, b: str) -> float:
    """Jaccard similarity over word shingles in [0, 1]."""
    if a == b:
        return 1.0
    sa, sb = word_shingles(a), word_shingles(b)
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    inter = len(sa & sb)
    union = len(sa | sb)
    return inter / union if union else 0.0


def resolve_transitions(
    old_units: dict[tuple[str, str], ClauseUnit],
    new_units: dict[tuple[str, str], ClauseUnit],
    *,
    min_words_structural: int = MIN_WORDS_STRUCTURAL,
    coverage: float = SPLIT_MERGE_COVERAGE,
) -> list[Transition]:
    """Classify atomic transitions between two clause maps keyed by (scope, path)."""
    transitions: list[Transition] = []
    matched_old: set[tuple[str, str]] = set()
    matched_new: set[tuple[str, str]] = set()

    # --- same-key continuity ---
    for key in set(old_units) & set(new_units):
        o, n = old_units[key], new_units[key]
        matched_old.add(key)
        matched_new.add(key)
        if o.text_hash == n.text_hash:
            transitions.append(
                Transition(TransitionType.EXACT, [key], [key], 1.0)
            )
        elif o.soft_text == n.soft_text:
            transitions.append(
                Transition(TransitionType.COSMETIC, [key], [key], 1.0)
            )
        else:
            sim = soft_similarity(o.soft_text, n.soft_text)
            transitions.append(
                Transition(TransitionType.SUBSTANTIVE_EDIT, [key], [key], sim)
            )

    unmatched_old = {k: old_units[k] for k in old_units if k not in matched_old}
    unmatched_new = {k: new_units[k] for k in new_units if k not in matched_new}

    # --- RENUMBER: identical soft body, different path ---
    by_soft_new: dict[str, list[tuple[str, str]]] = {}
    for k, u in unmatched_new.items():
        by_soft_new.setdefault(u.soft_text, []).append(k)

    renumbered_old: set[tuple[str, str]] = set()
    renumbered_new: set[tuple[str, str]] = set()
    for ok, ou in list(unmatched_old.items()):
        if len(ou.soft_text.split()) < min_words_structural:
            continue
        candidates = [
            nk
            for nk in by_soft_new.get(ou.soft_text, [])
            if nk not in renumbered_new
        ]
        if len(candidates) == 1:
            nk = candidates[0]
            transitions.append(
                Transition(TransitionType.RENUMBER, [ok], [nk], 1.0)
            )
            renumbered_old.add(ok)
            renumbered_new.add(nk)

    unmatched_old = {k: v for k, v in unmatched_old.items() if k not in renumbered_old}
    unmatched_new = {k: v for k, v in unmatched_new.items() if k not in renumbered_new}

    # --- SPLIT: one old → ≥2 new (shingle coverage) ---
    split_old: set[tuple[str, str]] = set()
    split_new: set[tuple[str, str]] = set()
    new_only = list(unmatched_new.items())
    for ok, ou in unmatched_old.items():
        words = ou.soft_text.split()
        if len(words) < max(min_words_structural, 2 * SHINGLE_K):
            continue
        sh0 = word_shingles(ou.soft_text)
        if not sh0:
            continue
        hits: list[tuple[str, str]] = []
        for nk, nu in new_only:
            if nk in split_new:
                continue
            sh1 = word_shingles(nu.soft_text)
            if not sh1:
                continue
            inter = len(sh0 & sh1)
            if inter >= SHINGLE_K and inter / len(sh1) >= 0.6:
                hits.append(nk)
        if len(hits) >= 2:
            hit_shingles = set()
            for nk in hits:
                hit_shingles |= word_shingles(unmatched_new[nk].soft_text)
            covered = len(sh0 & hit_shingles) / len(sh0)
            if covered >= coverage:
                transitions.append(
                    Transition(
                        TransitionType.SPLIT,
                        [ok],
                        hits,
                        covered,
                    )
                )
                split_old.add(ok)
                split_new.update(hits)

    unmatched_old = {k: v for k, v in unmatched_old.items() if k not in split_old}
    unmatched_new = {k: v for k, v in unmatched_new.items() if k not in split_new}

    # --- MERGE: ≥2 old → one new ---
    merge_old: set[tuple[str, str]] = set()
    merge_new: set[tuple[str, str]] = set()
    old_only = list(unmatched_old.items())
    for nk, nu in unmatched_new.items():
        words = nu.soft_text.split()
        if len(words) < max(min_words_structural, 2 * SHINGLE_K):
            continue
        sh1 = word_shingles(nu.soft_text)
        if not sh1:
            continue
        hits: list[tuple[str, str]] = []
        for ok, ou in old_only:
            if ok in merge_old:
                continue
            sh0 = word_shingles(ou.soft_text)
            if not sh0:
                continue
            inter = len(sh1 & sh0)
            if inter >= SHINGLE_K and inter / len(sh0) >= 0.6:
                hits.append(ok)
        if len(hits) >= 2:
            hit_shingles = set()
            for ok in hits:
                hit_shingles |= word_shingles(unmatched_old[ok].soft_text)
            covered = len(sh1 & hit_shingles) / len(sh1)
            if covered >= coverage:
                transitions.append(
                    Transition(
                        TransitionType.MERGE,
                        hits,
                        [nk],
                        covered,
                    )
                )
                merge_new.add(nk)
                merge_old.update(hits)

    unmatched_old = {k: v for k, v in unmatched_old.items() if k not in merge_old}
    unmatched_new = {k: v for k, v in unmatched_new.items() if k not in merge_new}

    for key in unmatched_old:
        transitions.append(Transition(TransitionType.DELETE, [key], [], 1.0))
    for key in unmatched_new:
        transitions.append(Transition(TransitionType.ADD, [], [key], 1.0))

    return transitions
