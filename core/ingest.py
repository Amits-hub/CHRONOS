"""Incremental historical ingestion over eCFR release commits.

Walks title history oldest→newest, parses changed section blobs with the Phase 1
parser/normalizer, resolves clause transitions, and maintains bitemporal rows.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.git_corpus import (
    NameStatusEntry,
    ReleaseCommit,
    commit_name_status,
    list_release_commits,
    normalize_title,
    path_metadata,
    section_number_from_path,
    show_blob,
    title_root,
)
from core.lineage import ClauseUnit, Transition, resolve_transitions
from core.normalizer import normalize_text, soft_normalize, text_hash
from core.parser import make_clause_key, parse_section
from db.models import (
    Clause,
    ClauseLineage,
    Document,
    Section,
    TransitionType,
)


def as_valid_ts(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=timezone.utc)


@dataclass
class ActiveClause:
    """Lightweight active-clause snapshot (DB row or in-memory dry-run)."""

    id: uuid.UUID
    clause_key: str
    local_key: tuple[str, str]
    unit: ClauseUnit
    section_id: uuid.UUID


@dataclass
class IngestStats:
    commits: int = 0
    files_seen: int = 0
    sections_touched: int = 0
    clauses_inserted: int = 0
    clauses_closed: int = 0
    lineage_rows: int = 0
    transitions: dict[str, int] = field(default_factory=dict)
    skipped_blobs: int = 0
    errors: list[str] = field(default_factory=list)

    def bump_transition(self, kind: TransitionType, n: int = 1) -> None:
        self.transitions[kind.value] = self.transitions.get(kind.value, 0) + n


def parse_section_units(
    text: str,
    *,
    title: str,
    section_number: str,
    defs_scope: bool = True,
) -> dict[tuple[str, str], ClauseUnit]:
    """Parse a section blob into local_key → ClauseUnit (enumerated clauses only)."""
    result = parse_section(text, defs_scope=defs_scope)
    units: dict[tuple[str, str], ClauseUnit] = {}
    for c in result.clauses:
        if c.kind != "clause" or not c.raw_tok:
            continue
        if not c.path or c.path == "__cite__":
            continue
        norm = normalize_text(c.text)
        unit = ClauseUnit(
            scope=c.scope or "",
            path=c.path,
            raw_tok=c.raw_tok,
            raw_text=c.text,
            normalized_text=norm,
            text_hash=text_hash(norm, already_normalized=True),
            soft_text=soft_normalize(norm),
            depth=c.depth,
            is_ambiguous=c.is_ambiguous,
        )
        key = unit.local_key
        # Stable collision suffix if reconstruction collides inside one file.
        base = key
        i = 2
        while key in units:
            key = (base[0], f"{base[1]}#{i}")
            i += 1
            unit = ClauseUnit(
                scope=unit.scope,
                path=key[1],
                raw_tok=unit.raw_tok,
                raw_text=unit.raw_text,
                normalized_text=unit.normalized_text,
                text_hash=unit.text_hash,
                soft_text=unit.soft_text,
                depth=unit.depth,
                is_ambiguous=unit.is_ambiguous,
            )
        units[key] = unit
    return units


def _clause_key_for(
    title: str, section_number: str, unit: ClauseUnit, *, defs_scope: bool = True
) -> str:
    return make_clause_key(
        title, section_number, unit.path, unit.scope, defs_scope=defs_scope
    )


def _local_key_from_clause_key(
    clause_key: str, *, reconstructed_path: str = ""
) -> tuple[str, str]:
    """Decode (path, scope) from ``title:section:path:scope:flag``."""
    parts = clause_key.split(":")
    if len(parts) < 5:
        return reconstructed_path or "", ""
    path = reconstructed_path or parts[2]
    scope = ":".join(parts[3:-1])
    return path, scope


class IngestEngine:
    """Historical ingest driver.

    ``dry_run=True`` keeps all state in memory and never writes to Postgres.
    """

    def __init__(
        self,
        repo: Path | str,
        session: Session | None = None,
        *,
        dry_run: bool = False,
        defs_scope: bool = True,
    ) -> None:
        self.repo = Path(repo)
        self.session = session
        self.dry_run = dry_run
        self.defs_scope = defs_scope
        self.stats = IngestStats()
        # dry-run / cache: title -> Document id; (title, section) -> Section id
        self._documents: dict[str, uuid.UUID] = {}
        self._sections: dict[tuple[str, str], uuid.UUID] = {}
        self._active: dict[uuid.UUID, dict[str, ActiveClause]] = {}
        self._section_meta: dict[uuid.UUID, dict[str, str | None]] = {}
        self._known_commits: set[str] = set()
        if dry_run and session is not None:
            raise ValueError("dry_run cannot be combined with a live Session")
        if not dry_run and session is None:
            raise ValueError("session is required unless dry_run=True")

        if not self.dry_run:
            assert self.session is not None
            # Pre-load known commit SHAs to ensure idempotency
            shas = self.session.scalars(select(ClauseLineage.commit_sha).distinct()).all()
            self._known_commits = set(shas)

    # ------------------------------------------------------------------ document / section

    def ensure_document(self, title: str, label: str | None = None) -> uuid.UUID:
        title = normalize_title(title)
        if title in self._documents:
            return self._documents[title]
        if self.dry_run:
            doc_id = uuid.uuid4()
            self._documents[title] = doc_id
            return doc_id

        assert self.session is not None
        row = self.session.scalar(select(Document).where(Document.title == title))
        if row is None:
            if label is None:
                try:
                    label = title_root(title, self.repo).rsplit("/", 1)[-1]
                except KeyError:
                    label = f"title-{title}"
            row = Document(id=uuid.uuid4(), title=title, label=label)
            self.session.add(row)
            self.session.flush()
        self._documents[title] = row.id
        return row.id

    def ensure_section(
        self,
        title: str,
        section_number: str,
        *,
        path: str | None = None,
        heading: str | None = None,
        is_range: bool = False,
    ) -> uuid.UUID:
        title = normalize_title(title)
        key = (title, section_number)
        meta = path_metadata(path) if path else {}
        doc_id = self.ensure_document(title, label=meta.get("title_label"))

        if key in self._sections:
            sid = self._sections[key]
            self._update_section_meta(sid, meta, heading, is_range)
            return sid

        if self.dry_run:
            sid = uuid.uuid4()
            self._sections[key] = sid
            self._active[sid] = {}
            self._section_meta[sid] = {
                "part": meta.get("part"),
                "chapter": meta.get("chapter"),
                "heading": heading,
            }
            return sid

        assert self.session is not None
        row = self.session.scalar(
            select(Section).where(
                Section.title == title, Section.section_number == section_number
            )
        )
        if row is None:
            row = Section(
                id=uuid.uuid4(),
                document_id=doc_id,
                title=title,
                section_number=section_number,
                part=meta.get("part"),
                chapter=meta.get("chapter"),
                current_heading=heading,
                is_range=is_range or ("-" in section_number and section_number.count(".") >= 2),
            )
            self.session.add(row)
            self.session.flush()
        else:
            if meta.get("part"):
                row.part = meta["part"]
            if meta.get("chapter"):
                row.chapter = meta["chapter"]
            if heading:
                row.current_heading = heading
            row.is_range = is_range or row.is_range

        self._sections[key] = row.id
        self._load_active(row.id)
        return row.id

    def _update_section_meta(
        self,
        section_id: uuid.UUID,
        meta: dict[str, str | None],
        heading: str | None,
        is_range: bool,
    ) -> None:
        if self.dry_run:
            sm = self._section_meta.setdefault(section_id, {})
            if meta.get("part"):
                sm["part"] = meta["part"]
            if meta.get("chapter"):
                sm["chapter"] = meta["chapter"]
            if heading:
                sm["heading"] = heading
            return
        assert self.session is not None
        row = self.session.get(Section, section_id)
        if row is None:
            return
        if meta.get("part"):
            row.part = meta["part"]
        if meta.get("chapter"):
            row.chapter = meta["chapter"]
        if heading:
            row.current_heading = heading
        if is_range:
            row.is_range = True

    def _load_active(self, section_id: uuid.UUID) -> None:
        if section_id in self._active:
            return
        if self.dry_run:
            self._active[section_id] = {}
            return
        assert self.session is not None
        rows = self.session.scalars(
            select(Clause).where(
                Clause.section_id == section_id, Clause.is_active.is_(True)
            )
        ).all()
        active: dict[str, ActiveClause] = {}
        for row in rows:
            path, scope = _local_key_from_clause_key(
                row.clause_key, reconstructed_path=row.reconstructed_path
            )
            unit = ClauseUnit(
                scope=scope,
                path=path,
                raw_tok="",
                raw_text=row.raw_text,
                normalized_text=row.normalized_text,
                text_hash=row.text_hash,
                soft_text=soft_normalize(row.normalized_text),
                depth=row.depth,
                is_ambiguous=row.is_ambiguous,
            )
            active[row.clause_key] = ActiveClause(
                id=row.id,
                clause_key=row.clause_key,
                local_key=(scope, path),
                unit=unit,
                section_id=section_id,
            )
        self._active[section_id] = active

    # ------------------------------------------------------------------ mutations

    def _close_clause(self, active: ActiveClause, valid_to: datetime) -> None:
        self.stats.clauses_closed += 1
        self._active[active.section_id].pop(active.clause_key, None)
        if self.dry_run:
            return
        assert self.session is not None
        row = self.session.get(Clause, active.id)
        if row is not None:
            row.valid_to = valid_to
            row.is_active = False

    def _insert_clause(
        self,
        *,
        section_id: uuid.UUID,
        title: str,
        section_number: str,
        unit: ClauseUnit,
        valid_from: datetime,
    ) -> ActiveClause:
        clause_key = _clause_key_for(
            title, section_number, unit, defs_scope=self.defs_scope
        )
        cid = uuid.uuid4()
        active = ActiveClause(
            id=cid,
            clause_key=clause_key,
            local_key=unit.local_key,
            unit=unit,
            section_id=section_id,
        )
        self._active.setdefault(section_id, {})[clause_key] = active
        self.stats.clauses_inserted += 1
        if self.dry_run:
            return active
        assert self.session is not None
        self.session.add(
            Clause(
                id=cid,
                section_id=section_id,
                clause_key=clause_key,
                reconstructed_path=unit.path,
                depth=unit.depth,
                is_ambiguous=unit.is_ambiguous,
                raw_text=unit.raw_text,
                normalized_text=unit.normalized_text,
                text_hash=unit.text_hash,
                valid_from=valid_from,
                valid_to=None,
                is_active=True,
            )
        )
        # Flush so clause_lineage FK targets exist in the same transaction.
        self.session.flush()
        return active

    def _insert_lineage(
        self,
        *,
        source_id: uuid.UUID | None,
        target_id: uuid.UUID | None,
        transition_type: TransitionType,
        commit_sha: str,
        confidence: float,
    ) -> None:
        self.stats.lineage_rows += 1
        self.stats.bump_transition(transition_type)
        if self.dry_run:
            return
        assert self.session is not None
        self.session.add(
            ClauseLineage(
                id=uuid.uuid4(),
                source_clause_id=source_id,
                target_clause_id=target_id,
                transition_type=transition_type,
                commit_sha=commit_sha[:40],
                confidence_score=confidence,
            )
        )

    # ------------------------------------------------------------------ apply diff

    def apply_section_version(
        self,
        *,
        title: str,
        section_number: str,
        path: str,
        text: str,
        release_date: date,
        commit_sha: str,
        is_range: bool = False,
    ) -> list[Transition]:
        if commit_sha in self._known_commits:
            self.stats.skipped_blobs += 1
            return []
        
        title = normalize_title(title)
        parsed = parse_section(text, defs_scope=self.defs_scope)
        heading = parsed.heading
        is_range = is_range or parsed.is_range
        section_id = self.ensure_section(
            title,
            section_number,
            path=path,
            heading=heading,
            is_range=is_range,
        )
        self._load_active(section_id)

        new_units = parse_section_units(
            text,
            title=title,
            section_number=section_number,
            defs_scope=self.defs_scope,
        )
        # Map active clauses by local_key for resolver
        old_by_local: dict[tuple[str, str], ClauseUnit] = {}
        active_by_local: dict[tuple[str, str], ActiveClause] = {}
        for ac in self._active.get(section_id, {}).values():
            old_by_local[ac.local_key] = ac.unit
            active_by_local[ac.local_key] = ac

        transitions = resolve_transitions(old_by_local, new_units)
        valid_from = as_valid_ts(release_date)
        new_active_by_local: dict[tuple[str, str], ActiveClause] = {}

        for tr in transitions:
            if tr.transition_type == TransitionType.EXACT:
                self.stats.bump_transition(TransitionType.EXACT)
                continue

            if tr.transition_type == TransitionType.COSMETIC:
                src = active_by_local[tr.source_keys[0]]
                self._close_clause(src, valid_from)
                tgt_unit = new_units[tr.target_keys[0]]
                tgt = self._insert_clause(
                    section_id=section_id,
                    title=title,
                    section_number=section_number,
                    unit=tgt_unit,
                    valid_from=valid_from,
                )
                new_active_by_local[tgt.local_key] = tgt
                self._insert_lineage(
                    source_id=src.id,
                    target_id=tgt.id,
                    transition_type=TransitionType.COSMETIC,
                    commit_sha=commit_sha,
                    confidence=tr.confidence,
                )
                continue

            if tr.transition_type == TransitionType.SUBSTANTIVE_EDIT:
                src = active_by_local[tr.source_keys[0]]
                self._close_clause(src, valid_from)
                tgt_unit = new_units[tr.target_keys[0]]
                tgt = self._insert_clause(
                    section_id=section_id,
                    title=title,
                    section_number=section_number,
                    unit=tgt_unit,
                    valid_from=valid_from,
                )
                new_active_by_local[tgt.local_key] = tgt
                self._insert_lineage(
                    source_id=src.id,
                    target_id=tgt.id,
                    transition_type=TransitionType.SUBSTANTIVE_EDIT,
                    commit_sha=commit_sha,
                    confidence=tr.confidence,
                )
                continue

            if tr.transition_type == TransitionType.RENUMBER:
                src = active_by_local[tr.source_keys[0]]
                self._close_clause(src, valid_from)
                tgt_unit = new_units[tr.target_keys[0]]
                tgt = self._insert_clause(
                    section_id=section_id,
                    title=title,
                    section_number=section_number,
                    unit=tgt_unit,
                    valid_from=valid_from,
                )
                new_active_by_local[tgt.local_key] = tgt
                self._insert_lineage(
                    source_id=src.id,
                    target_id=tgt.id,
                    transition_type=TransitionType.RENUMBER,
                    commit_sha=commit_sha,
                    confidence=tr.confidence,
                )
                continue

            if tr.transition_type == TransitionType.SPLIT:
                src = active_by_local[tr.source_keys[0]]
                self._close_clause(src, valid_from)
                for tk in tr.target_keys:
                    tgt_unit = new_units[tk]
                    tgt = self._insert_clause(
                        section_id=section_id,
                        title=title,
                        section_number=section_number,
                        unit=tgt_unit,
                        valid_from=valid_from,
                    )
                    new_active_by_local[tgt.local_key] = tgt
                    self._insert_lineage(
                        source_id=src.id,
                        target_id=tgt.id,
                        transition_type=TransitionType.SPLIT,
                        commit_sha=commit_sha,
                        confidence=tr.confidence,
                    )
                continue

            if tr.transition_type == TransitionType.MERGE:
                sources = [active_by_local[sk] for sk in tr.source_keys]
                for src in sources:
                    self._close_clause(src, valid_from)
                tgt_unit = new_units[tr.target_keys[0]]
                tgt = self._insert_clause(
                    section_id=section_id,
                    title=title,
                    section_number=section_number,
                    unit=tgt_unit,
                    valid_from=valid_from,
                )
                new_active_by_local[tgt.local_key] = tgt
                for src in sources:
                    self._insert_lineage(
                        source_id=src.id,
                        target_id=tgt.id,
                        transition_type=TransitionType.MERGE,
                        commit_sha=commit_sha,
                        confidence=tr.confidence,
                    )
                continue

            if tr.transition_type == TransitionType.DELETE:
                src = active_by_local[tr.source_keys[0]]
                self._close_clause(src, valid_from)
                self._insert_lineage(
                    source_id=src.id,
                    target_id=None,
                    transition_type=TransitionType.DELETE,
                    commit_sha=commit_sha,
                    confidence=1.0,
                )
                continue

            if tr.transition_type == TransitionType.ADD:
                tgt_unit = new_units[tr.target_keys[0]]
                tgt = self._insert_clause(
                    section_id=section_id,
                    title=title,
                    section_number=section_number,
                    unit=tgt_unit,
                    valid_from=valid_from,
                )
                new_active_by_local[tgt.local_key] = tgt
                self._insert_lineage(
                    source_id=None,
                    target_id=tgt.id,
                    transition_type=TransitionType.ADD,
                    commit_sha=commit_sha,
                    confidence=1.0,
                )
                continue

        self.stats.sections_touched += 1
        return transitions

    def delete_section_clauses(
        self,
        *,
        title: str,
        section_number: str,
        release_date: date,
        commit_sha: str,
    ) -> None:
        title = normalize_title(title)
        key = (title, section_number)
        if key not in self._sections and not self.dry_run:
            # May exist only in DB
            if self.session is not None:
                row = self.session.scalar(
                    select(Section).where(
                        Section.title == title,
                        Section.section_number == section_number,
                    )
                )
                if row is None:
                    return
                self._sections[key] = row.id
                self._load_active(row.id)
            else:
                return
        if key not in self._sections:
            return
        section_id = self._sections[key]
        self._load_active(section_id)
        valid_to = as_valid_ts(release_date)
        for ac in list(self._active.get(section_id, {}).values()):
            self._close_clause(ac, valid_to)
            self._insert_lineage(
                source_id=ac.id,
                target_id=None,
                transition_type=TransitionType.DELETE,
                commit_sha=commit_sha,
                confidence=1.0,
            )

    # ------------------------------------------------------------------ commit / title walk

    def _relevant_entries(
        self,
        entries: Iterable[NameStatusEntry],
        section_filter: set[str] | None,
    ) -> list[NameStatusEntry]:
        out: list[NameStatusEntry] = []
        for e in entries:
            path = e.path
            if not path.endswith(".md"):
                continue
            if section_number_from_path(path) is None and not (
                e.old_path and section_number_from_path(e.old_path)
            ):
                continue
            if section_filter is not None:
                nums = set()
                n = section_number_from_path(path)
                if n:
                    nums.add(n)
                if e.old_path:
                    on = section_number_from_path(e.old_path)
                    if on:
                        nums.add(on)
                if not nums.intersection(section_filter):
                    continue
            out.append(e)
        return out

    def process_commit(
        self,
        title: str,
        commit: ReleaseCommit,
        *,
        section_filter: set[str] | None = None,
    ) -> None:
        title = normalize_title(title)
        entries = self._relevant_entries(
            commit_name_status(self.repo, commit.sha, title),
            section_filter,
        )
        if not entries:
            return
        self.stats.commits += 1
        for entry in entries:
            self.stats.files_seen += 1
            try:
                self._process_entry(title, commit, entry)
            except Exception as exc:  # noqa: BLE001 — batch continues
                self.stats.errors.append(
                    f"{commit.sha[:8]} {entry.status} {entry.path}: {exc}"
                )

    def _process_entry(
        self, title: str, commit: ReleaseCommit, entry: NameStatusEntry
    ) -> None:
        status = entry.status
        if status.startswith("R"):
            old_num = (
                section_number_from_path(entry.old_path) if entry.old_path else None
            )
            new_num = section_number_from_path(entry.path)
            if old_num and new_num and old_num != new_num:
                # File-level section renumber: close old, ingest new.
                self.delete_section_clauses(
                    title=title,
                    section_number=old_num,
                    release_date=commit.release_date,
                    commit_sha=commit.sha,
                )
                blob = show_blob(self.repo, commit.sha, entry.path)
                if blob is None:
                    self.stats.skipped_blobs += 1
                    return
                self.apply_section_version(
                    title=title,
                    section_number=new_num,
                    path=entry.path,
                    text=blob,
                    release_date=commit.release_date,
                    commit_sha=commit.sha,
                )
                return
            # Pure directory rename or same section number: treat as modify.
            blob = show_blob(self.repo, commit.sha, entry.path)
            if blob is None:
                self.stats.skipped_blobs += 1
                return
            sec = new_num or old_num
            if not sec:
                return
            self.apply_section_version(
                title=title,
                section_number=sec,
                path=entry.path,
                text=blob,
                release_date=commit.release_date,
                commit_sha=commit.sha,
            )
            return

        if status == "D":
            sec = section_number_from_path(entry.path)
            if sec:
                self.delete_section_clauses(
                    title=title,
                    section_number=sec,
                    release_date=commit.release_date,
                    commit_sha=commit.sha,
                )
            return

        if status in {"A", "M"}:
            sec = section_number_from_path(entry.path)
            if not sec:
                return
            blob = show_blob(self.repo, commit.sha, entry.path)
            if blob is None:
                self.stats.skipped_blobs += 1
                return
            self.apply_section_version(
                title=title,
                section_number=sec,
                path=entry.path,
                text=blob,
                release_date=commit.release_date,
                commit_sha=commit.sha,
            )
            return

    def ingest_title(
        self,
        title: str,
        *,
        section_filter: set[str] | None = None,
        limit_commits: int | None = None,
        commit_limit_scan: int | None = None,
    ) -> IngestStats:
        """Ingest a title's release history oldest→newest.

        Parameters
        ----------
        section_filter:
            If set, only process these section numbers (e.g. ``{"12.1"}``).
        limit_commits:
            Stop after this many *processed* commits that touched matching files.
        commit_limit_scan:
            Cap how many release commits are listed from git (scan bound).
        """
        title = normalize_title(title)
        self.ensure_document(title)
        commits = list_release_commits(
            self.repo, title, limit=commit_limit_scan
        )
        processed = 0
        for commit in commits:
            before = self.stats.commits
            self.process_commit(title, commit, section_filter=section_filter)
            if self.stats.commits > before:
                processed += 1
                print(
                    f"[{processed}] {commit.release_date} {commit.sha[:8]} "
                    f"files={self.stats.files_seen} "
                    f"inserted={self.stats.clauses_inserted} "
                    f"lineage={self.stats.lineage_rows}",
                    flush=True,
                )
            if limit_commits is not None and processed >= limit_commits:
                break
        if not self.dry_run and self.session is not None:
            self.session.commit()
        return self.stats
