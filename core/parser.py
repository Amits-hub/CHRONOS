"""Deterministic eCFR section → clause splitter.

Production port of ``spike/clauselib.py`` with mid-line enumerator support
for forms like ``(b) *Caption.* (1) body…`` (Phase 0 D9 / section-304.3).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

HEAD_RE = re.compile(
    r"^#{1,6}\s+(§{1,2})\s*(?P<num>\S+(?:\s*-\s*\S+)?)\s*(?P<rest>.*)$"
)
LEAD_RE = re.compile(r"^(?P<chain>(?:\([A-Za-z0-9]{1,6}\))+)\s")
TOK_RE = re.compile(r"\(([A-Za-z0-9]{1,6})\)")
CITATION_RE = re.compile(r"^\\\[.*\\\]\s*$")
DEFTERM_RE = re.compile(r"^\*(?!\*)[^*]{1,120}\*")
# Line-start enum(s), italic caption, then a further mid-line enumerator.
MIDLINE_SPLIT_RE = re.compile(
    r"^(?P<head>(?:\([A-Za-z0-9]{1,6}\))+\s*\*[^*]{1,160}\*)\s+"
    r"(?P<tail>\([A-Za-z0-9]{1,6}\)\s+.+)$"
)

ROMAN_TOKENS = {
    "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
    "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx",
    "xxi", "xxii", "xxiii", "xxiv", "xxv", "xxvi", "xxvii", "xxviii", "xxix", "xxx",
}
AMBIGUOUS = set("ivxlcdm")

ALPHA_LOWER = "abcdefghijklmnopqrstuvwxyz"
ROMAN_SEQ = [
    "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
    "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx",
    "xxi", "xxii", "xxiii", "xxiv", "xxv", "xxvi", "xxvii", "xxviii", "xxix", "xxx",
]


@dataclass
class Clause:
    path: str
    raw_tok: str
    text: str
    line: int
    is_ambiguous: bool
    kind: str  # preamble | clause | citation | heading | defterm
    scope: str = ""

    @property
    def depth(self) -> int:
        if not self.path or self.path == "__cite__":
            return 0
        return self.path.count(".") + 1


@dataclass
class ParseResult:
    section_number: str | None
    heading: str | None
    is_range: bool
    reserved: bool
    extra_headings: list[tuple[int, str]] = field(default_factory=list)
    defterms: int = 0
    ambiguous_events: int = 0
    clauses: list[Clause] = field(default_factory=list)


def kinds_of(tok: str) -> list[str]:
    out: list[str] = []
    if tok.isdigit():
        out.append("digit")
        return out
    if tok.islower():
        if len(tok) == 1 and tok in ALPHA_LOWER:
            out.append("alpha-lower")
        if tok in ROMAN_TOKENS:
            out.append("roman-lower")
    elif tok.isupper():
        low = tok.lower()
        if len(tok) == 1:
            out.append("ALPHA-UPPER")
        if low in ROMAN_TOKENS:
            out.append("ROMAN-UPPER")
    return out


def succ(kind: str, tok: str) -> str | None:
    try:
        if kind == "digit":
            return str(int(tok) + 1)
        if kind == "alpha-lower":
            i = ALPHA_LOWER.index(tok)
            return ALPHA_LOWER[i + 1] if i + 1 < 26 else None
        if kind == "ALPHA-UPPER":
            i = ALPHA_LOWER.index(tok.lower())
            return ALPHA_LOWER[i + 1].upper() if i + 1 < 26 else None
        if kind == "roman-lower":
            i = ROMAN_SEQ.index(tok)
            return ROMAN_SEQ[i + 1] if i + 1 < len(ROMAN_SEQ) else None
        if kind == "ROMAN-UPPER":
            i = ROMAN_SEQ.index(tok.lower())
            return ROMAN_SEQ[i + 1].upper() if i + 1 < len(ROMAN_SEQ) else None
    except (ValueError, IndexError):
        return None
    return None


def first_of(kind: str) -> str | None:
    return {
        "digit": "1",
        "alpha-lower": "a",
        "ALPHA-UPPER": "A",
        "roman-lower": "i",
        "ROMAN-UPPER": "I",
    }.get(kind)


def make_clause_key(
    title: str,
    section_number: str,
    path: str,
    scope: str = "",
    *,
    defs_scope: bool = True,
) -> str:
    """Stable chunk key — never a filesystem path."""
    scope_flag = "1" if defs_scope else "0"
    return f"{title}:{section_number}:{path}:{scope}:{scope_flag}"


def _expand_midline(paragraph: str) -> list[str]:
    """Split ``(b) *Caption.* (1) body`` into two paragraphs for the state machine."""
    match = MIDLINE_SPLIT_RE.match(paragraph)
    if not match:
        return [paragraph]
    return [match.group("head"), match.group("tail")]


def _place_token(
    stack: list[tuple[str, str]], tok: str
) -> tuple[list[tuple[str, str]], bool]:
    """Place one enumerator token on the hierarchy stack. Returns (stack, ambiguous)."""
    cands = kinds_of(tok)
    amb = False

    for depth in range(len(stack) - 1, -1, -1):
        k, cur = stack[depth]
        if k in cands and succ(k, cur) == tok:
            stack = stack[:depth] + [(k, tok)]
            if (tok in AMBIGUOUS or tok.lower() in AMBIGUOUS) and len(cands) > 1:
                amb = True
            return stack, amb

    for k in cands:
        if first_of(k) == tok:
            stack = stack + [(k, tok)]
            if len(cands) > 1:
                amb = True
            return stack, amb

    k = cands[0] if cands else "unknown"
    repl = None
    for depth in range(len(stack) - 1, -1, -1):
        if stack[depth][0] == k:
            repl = depth
            break
    if repl is not None:
        stack = stack[:repl] + [(k, tok)]
    else:
        stack = stack + [(k, tok)]
    return stack, True


def parse_section(text: str, *, defs_scope: bool = False) -> ParseResult:
    """Split one section .md file into clauses.

    With ``defs_scope=True``, italic ``*Term.*`` paragraphs reset the
    enumeration stack (required for definitions files such as section-1.3).
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    result = ParseResult(
        section_number=None,
        heading=None,
        is_range=False,
        reserved=False,
    )
    stack: list[tuple[str, str]] = []
    scope = ""

    for idx, ln in enumerate(lines):
        s = ln.rstrip()
        if not s.strip():
            continue

        hm = HEAD_RE.match(s)
        if hm:
            if result.heading is None:
                result.heading = s
                result.section_number = hm.group("num")
                result.is_range = hm.group(1) == "§§"
                result.reserved = "[Reserved]" in s.replace("\\", "")
            else:
                result.extra_headings.append((idx, s))
            stack = []
            continue

        for paragraph in _expand_midline(s):
            if CITATION_RE.match(paragraph):
                result.clauses.append(
                    Clause(
                        path="__cite__",
                        raw_tok="",
                        text=paragraph,
                        line=idx,
                        is_ambiguous=False,
                        kind="citation",
                        scope=scope,
                    )
                )
                continue

            lm = LEAD_RE.match(paragraph)
            if not lm:
                if defs_scope and DEFTERM_RE.match(paragraph):
                    stack = []
                    scope = DEFTERM_RE.match(paragraph).group(0).strip("*").strip()
                    result.defterms += 1
                    result.clauses.append(
                        Clause(
                            path="",
                            raw_tok="",
                            text=paragraph,
                            line=idx,
                            is_ambiguous=False,
                            kind="defterm",
                            scope=scope,
                        )
                    )
                    continue
                path = ".".join(t for _, t in stack) if stack else ""
                result.clauses.append(
                    Clause(
                        path=path,
                        raw_tok="",
                        text=paragraph,
                        line=idx,
                        is_ambiguous=False,
                        kind="clause" if stack else "preamble",
                        scope=scope,
                    )
                )
                continue

            chain = TOK_RE.findall(lm.group("chain"))
            body = paragraph[lm.end() :]
            amb = False
            for tok in chain:
                stack, tok_amb = _place_token(stack, tok)
                amb = amb or tok_amb
            if amb:
                result.ambiguous_events += 1
            result.clauses.append(
                Clause(
                    path=".".join(t for _, t in stack),
                    raw_tok=lm.group("chain"),
                    text=body,
                    line=idx,
                    is_ambiguous=amb,
                    kind="clause",
                    scope=scope,
                )
            )

    return result
