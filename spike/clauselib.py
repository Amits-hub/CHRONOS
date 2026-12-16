#!/usr/bin/env python3
"""spike/clauselib.py -- shared clause splitter for the CHRONOS data spike.

NOT production code. A deliberately simple, auditable parser used only to
generate the statistics in docs/spike-findings.md.

Observed corpus facts this relies on (verified by spike/02_structure.py):
  * exactly one '##### § <num> <heading>' per file (3 exceptions in title 34)
  * clause enumerators are inline prose at line start: '(a) ', '(1) ', '(i) ', '(A) '
  * there is NO indentation anywhere, so nesting must be inferred
  * blank lines separate paragraphs

Hierarchy reconstruction uses the eCFR conventional alphabet cycle:
    lower-alpha -> digit -> lower-roman -> UPPER-ALPHA -> digit -> lower-roman
Ambiguous tokens (i, v, x, l, c, d, m and their uppercase) are counted so the
report can state how often the reconstruction is a guess rather than a fact.
"""
import re

HEAD_RE = re.compile(r"^#{1,6}\s+(§{1,2})\s*(?P<num>\S+(?:\s*-\s*\S+)?)\s*(?P<rest>.*)$")
# leading enumerator(s) at start of a paragraph: (a) / (b)(2) / (a)(1)(ii)
LEAD_RE = re.compile(r"^(?P<chain>(?:\([A-Za-z0-9]{1,6}\))+)\s")
TOK_RE = re.compile(r"\(([A-Za-z0-9]{1,6})\)")
CITATION_RE = re.compile(r"^\\\[.*\\\]\s*$")

ROMAN_TOKENS = {
    "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
    "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx",
    "xxi", "xxii", "xxiii", "xxiv", "xxv", "xxvi", "xxvii", "xxviii", "xxix", "xxx",
}
# tokens that are BOTH a valid single letter and a valid roman numeral
AMBIGUOUS = set("i v x l c d m")

ALPHA_LOWER = "abcdefghijklmnopqrstuvwxyz"
ROMAN_SEQ = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
             "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx",
             "xxi", "xxii", "xxiii", "xxiv", "xxv", "xxvi", "xxvii", "xxviii", "xxix", "xxx"]

# canonical eCFR depth cycle
CYCLE = ["alpha-lower", "digit", "roman-lower", "ALPHA-UPPER", "digit2", "roman-lower2"]


def kinds_of(tok):
    """All alphabets this token could plausibly belong to."""
    out = []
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


def succ(kind, tok):
    """Successor token in the given alphabet, or None."""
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


def first_of(kind):
    return {"digit": "1", "alpha-lower": "a", "ALPHA-UPPER": "A",
            "roman-lower": "i", "ROMAN-UPPER": "I"}.get(kind)


# An unenumerated paragraph that opens with an italicised term, e.g.
#   "*Agricultural commodity.* This term means:"
# In definitions sections this is the ONLY marker that enumeration scope resets.
# It is semantic, not structural -- see docs/spike-findings.md A3.
DEFTERM_RE = re.compile(r"^\*(?!\*)[^*]{1,120}\*")


def parse_section(text, defs_scope=False):
    """Split one section .md file into clauses.

    defs_scope=False reproduces a naive state machine (nests forever through
    definition lists). defs_scope=True resets the enumeration stack at each
    italicised definition term. Both are reported so the cost of the missing
    structural marker is visible.

    Returns (meta, clauses) where clauses is a list of dicts:
      path       reconstructed dotted path, e.g. 'a.1.ii'  ('' = section preamble)
      raw_tok    the literal enumerator chain as written, e.g. '(a)(1)'
      text       clause body text (enumerator stripped)
      line       0-based line index of the paragraph in the file
      ambiguous  True if hierarchy placement was a guess
      kind       'preamble' | 'clause' | 'citation' | 'heading' | 'defterm'
      scope      the definition term currently in force ('' if none)
    """
    lines = text.split("\n")
    meta = {"heading": None, "section_num": None, "extra_headings": [],
            "reserved": False, "range": False, "defterms": 0}
    clauses = []
    stack = []          # list of (kind, tok)
    ambiguous_events = 0
    scope = ""

    for idx, ln in enumerate(lines):
        s = ln.rstrip()
        if not s.strip():
            continue
        hm = HEAD_RE.match(s)
        if hm:
            if meta["heading"] is None:
                meta["heading"] = s
                meta["section_num"] = hm.group("num")
                meta["range"] = hm.group(1) == "§§"
                meta["reserved"] = "[Reserved]" in s.replace("\\", "")
            else:
                meta["extra_headings"].append((idx, s))
            stack = []
            continue
        if CITATION_RE.match(s):
            clauses.append({"path": "__cite__", "raw_tok": "", "text": s,
                            "line": idx, "ambiguous": False, "kind": "citation",
                            "scope": scope})
            continue

        lm = LEAD_RE.match(s)
        if not lm:
            # unenumerated paragraph: preamble, definition term, or continuation
            if defs_scope and DEFTERM_RE.match(s):
                stack = []
                scope = DEFTERM_RE.match(s).group(0).strip("*").strip()
                meta["defterms"] += 1
                clauses.append({"path": "", "raw_tok": "", "text": s, "line": idx,
                                "ambiguous": False, "kind": "defterm", "scope": scope})
                continue
            path = ".".join(t for _, t in stack) if stack else ""
            clauses.append({"path": path, "raw_tok": "", "text": s, "line": idx,
                            "ambiguous": False,
                            "kind": "clause" if stack else "preamble",
                            "scope": scope})
            continue

        chain = TOK_RE.findall(lm.group("chain"))
        body = s[lm.end():]
        amb = False
        for j, tok in enumerate(chain):
            cands = kinds_of(tok)
            placed = False
            # 1) does it continue an existing level (successor of that level's token)?
            for depth in range(len(stack) - 1, -1, -1):
                k, cur = stack[depth]
                if k in cands and succ(k, cur) == tok:
                    stack = stack[:depth] + [(k, tok)]
                    placed = True
                    if tok in AMBIGUOUS or tok.lower() in AMBIGUOUS:
                        if len(cands) > 1:
                            amb = True
                    break
            if placed:
                continue
            # 2) does it open a new deeper level (is it that alphabet's first token)?
            for k in cands:
                if first_of(k) == tok:
                    stack = stack + [(k, tok)]
                    placed = True
                    if len(cands) > 1:
                        amb = True
                    break
            if placed:
                continue
            # 3) restart / gap / out-of-sequence: replace same-alphabet level if present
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
            amb = True
        if amb:
            ambiguous_events += 1
        clauses.append({"path": ".".join(t for _, t in stack),
                        "raw_tok": lm.group("chain"), "text": body, "line": idx,
                        "ambiguous": amb, "kind": "clause", "scope": scope})

    meta["ambiguous_events"] = ambiguous_events
    return meta, clauses


def norm_soft(s):
    """Normalise away whitespace / casing / punctuation for the B5 buckets."""
    s = s.lower()
    s = re.sub(r"[‘’“”]", "'", s)
    s = re.sub(r"[–—−]", "-", s)
    s = re.sub(r"[^\w\s]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def norm_ws(s):
    return re.sub(r"\s+", " ", s).strip()


def toks(s):
    """Crude whitespace token count -- stated as such in the report."""
    return len(s.split())
