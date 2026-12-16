"""Release-date extraction from eCFR corpus commit subjects.

Git author/committer dates in corpus_ecfr are 2026 backfill artifacts.
Legal effective timestamps live only in subjects of the form:
  release: YYYY-MM-DD
"""

from __future__ import annotations

import re
import subprocess
from datetime import date
from pathlib import Path

RELEASE_RE = re.compile(r"^release:\s*(\d{4}-\d{2}-\d{2})\s*$")


def parse_release_subject(subject: str) -> date:
    """Parse a commit subject into a calendar date. Raises ValueError if invalid."""
    subject = subject.strip()
    match = RELEASE_RE.match(subject)
    if not match:
        raise ValueError(f"commit subject is not a release date: {subject!r}")
    return date.fromisoformat(match.group(1))


def release_date_from_commit(repo: Path | str, sha: str) -> date:
    """Read ``git log -1 --format=%s <sha>`` and parse the release date.

    Never uses author/committer timestamps.
    """
    repo_path = Path(repo)
    result = subprocess.run(
        ["git", "-C", str(repo_path), "log", "-1", "--format=%s", sha],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"git log failed for {sha}: {err}")
    subject = result.stdout.strip()
    if not subject:
        raise RuntimeError(f"empty commit subject for {sha}")
    return parse_release_subject(subject)
