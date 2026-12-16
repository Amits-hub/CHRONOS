"""Point-in-time temporal retrieval and hybrid search over the clause store."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import and_, cast, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.types import Float

from core.embeddings import EmbeddingProvider, get_default_embedder
from core.git_corpus import normalize_title
from core.ingest import as_valid_ts
from db.models import Clause, ClauseLineage, Section, TransitionType

# Friendly CLI forms → canonical clause_key pieces
# Accepts: title01/sec12.1/para(a) | 01/12.1/a | 1-12.1-b.1
_FRIENDLY_KEY_RE = re.compile(
    r"""
    ^\s*
    (?:title[-_/]?)?(?P<title>\d+)
    [/_.\s-]+
    (?:sec(?:tion)?[-_/]?)?
    (?P<section>\d+(?:\.\d+)+(?:-\d+(?:\.\d+)+)?)
    (?:
        [/_.\s-]+
        (?:para|path|cl|clause)?[-_/()]*
        (?P<path>[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*)
    )?
    \s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)


@dataclass(frozen=True)
class ClauseHit:
    """One temporally valid clause row (optionally scored by hybrid search)."""

    id: uuid.UUID
    clause_key: str
    section_id: uuid.UUID
    title: str
    section_number: str
    reconstructed_path: str
    raw_text: str
    normalized_text: str
    text_hash: str
    valid_from: datetime
    valid_to: datetime | None
    is_active: bool
    score: float | None = None
    match_mode: str | None = None  # "vector" | "keyword" | None


@dataclass(frozen=True)
class TimelineEdge:
    transition_type: TransitionType
    commit_sha: str
    confidence_score: float
    source_clause_id: uuid.UUID | None
    target_clause_id: uuid.UUID | None
    effective_date: date | None = None


@dataclass
class TimelineEvent:
    """One version interval in a clause's evolution."""

    clause: ClauseHit
    inbound: list[TimelineEdge] = field(default_factory=list)
    outbound: list[TimelineEdge] = field(default_factory=list)


def as_of_timestamp(as_of_date: date) -> datetime:
    """Convert a calendar date to the UTC midnight used by ingest."""
    return as_valid_ts(as_of_date)


def temporal_validity_clause(as_of_date: date):
    """SQLAlchemy predicate: clause is legally in force on ``as_of_date``.

    Half-open window: ``valid_from <= as_of AND (valid_to IS NULL OR valid_to > as_of)``.
    """
    ts = as_of_timestamp(as_of_date)
    return and_(
        Clause.valid_from <= ts,
        or_(Clause.valid_to.is_(None), Clause.valid_to > ts),
    )


def normalize_clause_key_query(value: str, *, defs_scope: bool = True) -> str:
    """Accept canonical keys or friendly forms like ``title01/sec12.1/para(a)``."""
    raw = value.strip()
    if not raw:
        raise ValueError("empty clause key")

    # Already canonical: title:section:path:scope:flag
    parts = raw.split(":")
    if len(parts) >= 5 and parts[0].isdigit():
        title = normalize_title(parts[0])
        section = parts[1]
        path = parts[2]
        scope = ":".join(parts[3:-1])
        flag = parts[-1] if parts[-1] in {"0", "1"} else ("1" if defs_scope else "0")
        return f"{title}:{section}:{path}:{scope}:{flag}"

    m = _FRIENDLY_KEY_RE.match(raw.replace("(", "").replace(")", ""))
    if not m or not m.group("path"):
        # Bare path under a known section is not enough — require title+section.
        raise ValueError(
            f"unrecognized clause key {value!r}; "
            "expected '01:12.1:a::1' or 'title01/sec12.1/para(a)'"
        )
    title = normalize_title(m.group("title"))
    section = m.group("section")
    path = m.group("path").lstrip(".")
    flag = "1" if defs_scope else "0"
    return f"{title}:{section}:{path}::{flag}"


def _clause_to_hit(
    row: Clause,
    *,
    title: str | None = None,
    section_number: str | None = None,
    score: float | None = None,
    match_mode: str | None = None,
) -> ClauseHit:
    # Prefer joined Section attrs when provided; else parse from clause_key.
    t, sec = title, section_number
    if t is None or sec is None:
        bits = row.clause_key.split(":")
        t = t or (bits[0] if bits else "")
        sec = sec or (bits[1] if len(bits) > 1 else "")
    return ClauseHit(
        id=row.id,
        clause_key=row.clause_key,
        section_id=row.section_id,
        title=t,
        section_number=sec,
        reconstructed_path=row.reconstructed_path,
        raw_text=row.raw_text,
        normalized_text=row.normalized_text,
        text_hash=row.text_hash,
        valid_from=row.valid_from,
        valid_to=row.valid_to,
        is_active=row.is_active,
        score=score,
        match_mode=match_mode,
    )


class TemporalQueryEngine:
    """Bitemporal point-in-time lookup, lineage timeline, and hybrid search."""

    def __init__(
        self,
        session: Session,
        *,
        embedder: EmbeddingProvider | None = None,
    ) -> None:
        self.session = session
        self.embedder = embedder if embedder is not None else get_default_embedder()

    # ------------------------------------------------------------------ filters

    def _section_filters(
        self,
        *,
        title: str | None = None,
        section: str | None = None,
        clause_key: str | None = None,
    ):
        filters = []
        if title is not None:
            filters.append(Section.title == normalize_title(title))
        if section is not None:
            filters.append(Section.section_number == section)
        if clause_key is not None:
            filters.append(Clause.clause_key == normalize_clause_key_query(clause_key))
        return filters

    # ------------------------------------------------------------------ as-of

    def clauses_as_of(
        self,
        as_of_date: date,
        *,
        title: str | None = None,
        section: str | None = None,
        clause_key: str | None = None,
        path: str | None = None,
    ) -> list[ClauseHit]:
        """Return clauses legally in force on ``as_of_date`` (no future/expired)."""
        stmt = (
            select(Clause, Section.title, Section.section_number)
            .join(Section, Clause.section_id == Section.id)
            .where(temporal_validity_clause(as_of_date))
        )
        for f in self._section_filters(
            title=title, section=section, clause_key=clause_key
        ):
            stmt = stmt.where(f)
        if path is not None:
            stmt = stmt.where(Clause.reconstructed_path == path)
        stmt = stmt.order_by(
            Section.title, Section.section_number, Clause.reconstructed_path
        )

        hits: list[ClauseHit] = []
        for row, t, sec in self.session.execute(stmt).all():
            hits.append(_clause_to_hit(row, title=t, section_number=sec))
        return hits

    def section_as_of(
        self,
        title: str,
        section: str,
        as_of_date: date,
    ) -> list[ClauseHit]:
        """Convenience: all active clauses for one section on ``as_of_date``."""
        return self.clauses_as_of(as_of_date, title=title, section=section)

    # ------------------------------------------------------------------ timeline

    def timeline(
        self,
        *,
        clause_key: str | None = None,
        clause_id: uuid.UUID | None = None,
    ) -> list[TimelineEvent]:
        """Reconstruct chronological version history for a clause identity."""
        if clause_key is None and clause_id is None:
            raise ValueError("clause_key or clause_id is required")

        if clause_id is not None:
            seed = self.session.get(Clause, clause_id)
            if seed is None:
                return []
            key = seed.clause_key
        else:
            assert clause_key is not None
            key = normalize_clause_key_query(clause_key)

        versions = self.session.scalars(
            select(Clause)
            .where(Clause.clause_key == key)
            .order_by(Clause.valid_from.asc(), Clause.transaction_time.asc())
        ).all()
        if not versions:
            return []

        ids = [v.id for v in versions]
        edges = self.session.scalars(
            select(ClauseLineage).where(
                or_(
                    ClauseLineage.source_clause_id.in_(ids),
                    ClauseLineage.target_clause_id.in_(ids),
                )
            )
        ).all()

        # Map clause_id → valid_from date for edge annotation
        effective = {
            v.id: (
                v.valid_from.date()
                if isinstance(v.valid_from, datetime)
                else v.valid_from
            )
            for v in versions
        }

        inbound: dict[uuid.UUID, list[TimelineEdge]] = {i: [] for i in ids}
        outbound: dict[uuid.UUID, list[TimelineEdge]] = {i: [] for i in ids}
        for e in edges:
            te = TimelineEdge(
                transition_type=e.transition_type,
                commit_sha=e.commit_sha,
                confidence_score=e.confidence_score,
                source_clause_id=e.source_clause_id,
                target_clause_id=e.target_clause_id,
                effective_date=(
                    effective.get(e.target_clause_id)
                    if e.target_clause_id
                    else effective.get(e.source_clause_id)
                ),
            )
            if e.target_clause_id in inbound:
                inbound[e.target_clause_id].append(te)
            if e.source_clause_id in outbound:
                outbound[e.source_clause_id].append(te)

        section_ids = {v.section_id for v in versions}
        sections = {
            s.id: s
            for s in self.session.scalars(
                select(Section).where(Section.id.in_(section_ids))
            ).all()
        }

        events: list[TimelineEvent] = []
        for v in versions:
            sec = sections.get(v.section_id)
            hit = _clause_to_hit(
                v,
                title=sec.title if sec else None,
                section_number=sec.section_number if sec else None,
            )
            events.append(
                TimelineEvent(
                    clause=hit,
                    inbound=inbound.get(v.id, []),
                    outbound=outbound.get(v.id, []),
                )
            )
        return events

    # ------------------------------------------------------------------ hybrid search

    def _any_embeddings_in_scope(
        self,
        as_of_date: date,
        *,
        title: str | None,
        section: str | None,
    ) -> bool:
        stmt = (
            select(func.count())
            .select_from(Clause)
            .join(Section, Clause.section_id == Section.id)
            .where(temporal_validity_clause(as_of_date))
            .where(Clause.embedding.is_not(None))
        )
        for f in self._section_filters(title=title, section=section):
            stmt = stmt.where(f)
        return int(self.session.scalar(stmt) or 0) > 0

    def hybrid_search(
        self,
        query_text: str,
        as_of_date: date,
        *,
        top_k: int = 5,
        title: str | None = None,
        section: str | None = None,
        force_keyword: bool = False,
    ) -> list[ClauseHit]:
        """Vector (cosine) search under a strict ``as_of_date`` window.

        Falls back to ILIKE / ``ts_rank`` keyword match when embeddings are
        unpopulated in the filtered scope (or ``force_keyword=True``).
        """
        query_text = (query_text or "").strip()
        if not query_text:
            return []
        if top_k < 1:
            raise ValueError("top_k must be >= 1")

        use_vector = (not force_keyword) and self._any_embeddings_in_scope(
            as_of_date, title=title, section=section
        )
        if use_vector:
            return self._vector_search(
                query_text,
                as_of_date,
                top_k=top_k,
                title=title,
                section=section,
            )
        return self._keyword_search(
            query_text,
            as_of_date,
            top_k=top_k,
            title=title,
            section=section,
        )

    def _vector_search(
        self,
        query_text: str,
        as_of_date: date,
        *,
        top_k: int,
        title: str | None,
        section: str | None,
    ) -> list[ClauseHit]:
        qvec = self.embedder.embed_one(query_text)
        # cosine_distance ∈ [0, 2]; convert to similarity score ∈ [-1, 1] approx
        distance = Clause.embedding.cosine_distance(qvec)
        score_expr = (cast(1, Float) - distance).label("score")

        stmt = (
            select(Clause, Section.title, Section.section_number, score_expr)
            .join(Section, Clause.section_id == Section.id)
            .where(temporal_validity_clause(as_of_date))
            .where(Clause.embedding.is_not(None))
        )
        for f in self._section_filters(title=title, section=section):
            stmt = stmt.where(f)
        stmt = stmt.order_by(distance.asc()).limit(top_k)

        hits: list[ClauseHit] = []
        for row, t, sec, score in self.session.execute(stmt).all():
            hits.append(
                _clause_to_hit(
                    row,
                    title=t,
                    section_number=sec,
                    score=float(score) if score is not None else None,
                    match_mode="vector",
                )
            )
        return hits

    def _keyword_search(
        self,
        query_text: str,
        as_of_date: date,
        *,
        top_k: int,
        title: str | None,
        section: str | None,
    ) -> list[ClauseHit]:
        """ILIKE + PostgreSQL FTS ranking (BM25-like ``ts_rank``)."""
        tokens = [t for t in re.findall(r"[A-Za-z0-9]+", query_text) if len(t) > 1]
        if not tokens:
            tokens = [query_text]

        # Prefer FTS when available; always require at least one ILIKE hit.
        ts_query = " & ".join(tokens)
        rank = func.ts_rank(
            func.to_tsvector("english", Clause.normalized_text),
            func.plainto_tsquery("english", query_text),
        )
        ilike_preds = [
            Clause.normalized_text.ilike(f"%{tok}%") for tok in tokens[:8]
        ]
        stmt = (
            select(Clause, Section.title, Section.section_number, rank.label("score"))
            .join(Section, Clause.section_id == Section.id)
            .where(temporal_validity_clause(as_of_date))
            .where(or_(*ilike_preds))
        )
        for f in self._section_filters(title=title, section=section):
            stmt = stmt.where(f)
        stmt = stmt.order_by(rank.desc(), Clause.reconstructed_path.asc()).limit(top_k)

        hits: list[ClauseHit] = []
        for row, t, sec, score in self.session.execute(stmt).all():
            hits.append(
                _clause_to_hit(
                    row,
                    title=t,
                    section_number=sec,
                    score=float(score) if score is not None else 0.0,
                    match_mode="keyword",
                )
            )
        # Keep unused local quiet for linters when FTS string unused as bind
        _ = ts_query
        return hits

    # ------------------------------------------------------------------ embed backfill

    def backfill_embeddings(
        self,
        *,
        title: str | None = None,
        section: str | None = None,
        only_missing: bool = True,
        batch_size: int = 64,
    ) -> int:
        """Compute and store embeddings for matching clause rows. Returns count."""
        stmt = select(Clause).join(Section, Clause.section_id == Section.id)
        for f in self._section_filters(title=title, section=section):
            stmt = stmt.where(f)
        if only_missing:
            stmt = stmt.where(Clause.embedding.is_(None))
        rows = list(self.session.scalars(stmt).all())
        updated = 0
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            vectors = self.embedder.embed([r.normalized_text for r in batch])
            for row, vec in zip(batch, vectors):
                row.embedding = vec
                updated += 1
            self.session.flush()
        self.session.commit()
        return updated
