"""Idempotent text normalization for hashing and change detection.

Phase 0 B5: 88.3% of "identical" version pairs were trailing-whitespace /
blank-line churn; another 6.5% were editorial amendment-link notes.
"""

from __future__ import annotations

import hashlib
import re

# Escaped markdown form as stored in the eCFR mirror, plus plain variants.
AMENDMENT_LINK_RE = re.compile(
    r"^\\?\[Link to an amendment.*\]\\?$",
    re.IGNORECASE,
)
NOTE_RE = re.compile(r"^Link to an amendment published at", re.IGNORECASE)


def normalize_text(text: str) -> str:
    """Normalize corpus text for stable SHA-256 hashing.

    Steps:
      1. CRLF / CR → LF
      2. Strip trailing whitespace per line
      3. Drop editorial amendment-link paragraphs
      4. Collapse runs of blank lines to a single blank line
      5. Strip a trailing blank line (corpus files lack a final newline)
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.rstrip() for ln in text.split("\n")]

    kept: list[str] = []
    for ln in lines:
        stripped = ln.strip()
        if AMENDMENT_LINK_RE.match(stripped) or NOTE_RE.match(stripped):
            continue
        kept.append(ln)

    collapsed: list[str] = []
    blank = False
    for ln in kept:
        if not ln.strip():
            if not blank:
                collapsed.append("")
            blank = True
        else:
            collapsed.append(ln)
            blank = False

    while collapsed and not collapsed[-1].strip():
        collapsed.pop()

    return "\n".join(collapsed)


def text_hash(text: str, *, already_normalized: bool = False) -> str:
    """SHA-256 hex digest of normalized UTF-8 text."""
    payload = text if already_normalized else normalize_text(text)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def soft_normalize(text: str) -> str:
    """Collapse casing / punctuation / whitespace for cosmetic comparisons (Phase 0 B5)."""
    s = text.lower()
    s = re.sub(r"[‘’“”]", "'", s)
    s = re.sub(r"[–—−]", "-", s)
    s = re.sub(r"[^\w\s]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s
