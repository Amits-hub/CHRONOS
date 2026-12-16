"""Targeted git helpers for the blobless eCFR corpus clone.

Never use ``git cat-file --batch``. Prefer ``git log`` / ``git show <sha>:<path>``.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from core.temporal import parse_release_subject

# Sparse-checked titles in Phase 0; other titles may appear in history only.
TITLE_ROOTS: dict[str, str] = {
    "01": "ecfr/title-01-General-Provisions",
    "1": "ecfr/title-01-General-Provisions",
    "17": "ecfr/title-17-Commodity-Securities-Exchanges",
    "34": "ecfr/title-34-Education",
}

SECTION_FILE_RE = re.compile(r"(?i)(?:^|/)section-(.+)\.md$")
TITLE_DIR_RE = re.compile(r"(?i)^title-0*(\d+)-")


@dataclass(frozen=True)
class ReleaseCommit:
    sha: str
    release_date: date
    subject: str


@dataclass(frozen=True)
class NameStatusEntry:
    status: str  # A | M | D | Rxxx
    path: str
    old_path: str | None = None

    @property
    def is_rename(self) -> bool:
        return self.status.startswith("R")

    @property
    def rename_score(self) -> int | None:
        if not self.is_rename:
            return None
        try:
            return int(self.status[1:])
        except ValueError:
            return None


def normalize_title(title: str) -> str:
    t = title.strip()
    if t.isdigit():
        return f"{int(t):02d}" if int(t) < 100 else str(int(t))
    return t


def title_root(title: str, repo: Path | None = None) -> str:
    """Return the ``ecfr/title-…`` prefix for a CFR title number."""
    key = normalize_title(title)
    if key in TITLE_ROOTS:
        return TITLE_ROOTS[key]
    # Fall back to scanning the working tree when present.
    if repo is not None:
        ecfr = Path(repo) / "ecfr"
        if ecfr.is_dir():
            for child in sorted(ecfr.iterdir()):
                m = TITLE_DIR_RE.match(child.name)
                if m and normalize_title(m.group(1)) == key:
                    return f"ecfr/{child.name}"
    raise KeyError(f"unknown title {title!r}; known: {sorted(set(TITLE_ROOTS))}")


def run_git(repo: Path | str, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {err}")
    return result.stdout


def list_release_commits(
    repo: Path | str,
    title: str,
    *,
    limit: int | None = None,
) -> list[ReleaseCommit]:
    """Oldest-first release commits that touch the title tree."""
    root = title_root(title, Path(repo))
    out = run_git(
        repo,
        "log",
        "--reverse",
        "--format=%H\t%s",
        "--",
        root,
    )
    commits: list[ReleaseCommit] = []
    for line in out.splitlines():
        if not line.strip():
            continue
        sha, _, subject = line.partition("\t")
        try:
            rel = parse_release_subject(subject)
        except ValueError:
            continue
        commits.append(ReleaseCommit(sha=sha, release_date=rel, subject=subject.strip()))
        if limit is not None and len(commits) >= limit:
            break
    return commits


def commit_name_status(
    repo: Path | str,
    sha: str,
    title: str,
) -> list[NameStatusEntry]:
    """Per-commit file deltas under the title prefix (rename-aware)."""
    root = title_root(title, Path(repo))
    out = run_git(
        repo,
        "diff-tree",
        "-r",
        "--no-commit-id",
        "--name-status",
        "-M",
        "--find-renames=50%",
        sha,
        "--",
        root,
    )
    entries: list[NameStatusEntry] = []
    for line in out.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        status = parts[0]
        if status.startswith("R") and len(parts) >= 3:
            entries.append(
                NameStatusEntry(status=status, path=parts[2], old_path=parts[1])
            )
        elif len(parts) >= 2:
            entries.append(NameStatusEntry(status=status, path=parts[1], old_path=None))
    return entries


def show_blob(repo: Path | str, sha: str, path: str) -> str | None:
    """Return file contents at ``sha:path``, or None if missing/unreadable."""
    result = subprocess.run(
        ["git", "-C", str(repo), "show", f"{sha}:{path}"],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    return result.stdout.decode("utf-8", "replace")


def section_number_from_path(path: str) -> str | None:
    m = SECTION_FILE_RE.search(path.replace("\\", "/"))
    return m.group(1) if m else None


def path_metadata(path: str) -> dict[str, str | None]:
    """Extract part/chapter/title-label directory slugs from a corpus path."""
    meta: dict[str, str | None] = {
        "part": None,
        "chapter": None,
        "title_label": None,
        "subpart": None,
    }
    for part in path.replace("\\", "/").split("/"):
        low = part.lower()
        if low.startswith("part-"):
            meta["part"] = part
        elif low.startswith("chapter-"):
            meta["chapter"] = part
        elif low.startswith("title-"):
            meta["title_label"] = part
        elif low.startswith("subpart-"):
            meta["subpart"] = part
    return meta


def looks_like_definitions(path: str, heading: str | None = None) -> bool:
    p = path.replace("\\", "/").lower()
    if "definitions" in p:
        return True
    if heading and re.search(r"definitions?", heading, re.I):
        return True
    return False
