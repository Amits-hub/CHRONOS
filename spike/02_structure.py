#!/usr/bin/env python3
"""spike/02_structure.py -- Question A: how are clause identifiers represented?

Answers:
  A1  representation of identifiers (heading / bold / inline prose)
  A2  do identifiers collide or repeat within a file?
  A3  natural chunking unit, per title

Usage (from CHRONOS root):
  python spike/02_structure.py
Read-only. Reads the working tree at HEAD (sparse checkout: titles 1, 17, 34).
"""
import re, os, sys, json
from collections import Counter, defaultdict

REPO = os.environ.get("REPO", "corpus_ecfr")
TITLES = {
    "01": "ecfr/title-01-General-Provisions",
    "17": "ecfr/title-17-Commodity-Securities-Exchanges",
    "34": "ecfr/title-34-Education",
}

# A leading enumerator at the very start of a line, e.g. "(a) ", "(2) ", "(iv) ", "(A) "
ENUM_LEAD = re.compile(r"^\((?P<tok>[A-Za-z0-9]{1,5})\)\s")
# Chained enumerators at line start, e.g. "(b)(2) " or "(a)(1)(ii) "
ENUM_CHAIN = re.compile(r"^(\([A-Za-z0-9]{1,5}\)){2,}\s")
# Section heading
HEAD = re.compile(r"^(#{1,6})\s+(§{1,2})\s*(?P<num>[^\s]+(?:\s*-\s*[^\s]+)?)\s*(?P<rest>.*)$")
# Bold / italic emphasis at line start
BOLD_LEAD = re.compile(r"^\*\*")
ITAL_LEAD = re.compile(r"^\*(?!\*)")
# An enumerator wrapped in emphasis, e.g. "**(a)**" or "*(a)*"
ENUM_EMPH = re.compile(r"^(\*\*|\*)\((?P<tok>[A-Za-z0-9]{1,5})\)")
# Identifier appearing mid-prose as a cross-reference
XREF = re.compile(r"paragraph\s+\((?P<tok>[A-Za-z0-9]{1,5})\)", re.I)

ROMAN = set("i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii xix xx".split())

def classify(tok):
    if tok.isdigit():
        return "digit"
    if tok.islower():
        return "roman-lower" if tok in ROMAN else "alpha-lower"
    if tok.isupper():
        return "ROMAN-UPPER" if tok.lower() in ROMAN else "ALPHA-UPPER"
    return "mixed"

def files(root):
    for dp, _, fns in os.walk(root):
        for fn in sorted(fns):
            if fn.endswith(".md"):
                yield os.path.join(dp, fn)

def main():
    os.chdir(REPO)
    report = {}
    for tnum, root in TITLES.items():
        st = {
            "files": 0, "headings": 0, "heading_levels": Counter(),
            "lead_enum_lines": 0, "chain_enum_lines": 0,
            "emph_enum_lines": 0, "bold_lead_lines": 0, "ital_lead_lines": 0,
            "enum_kinds": Counter(), "first_enum_tok": Counter(),
            "files_with_no_enum": 0, "files_with_dup_lead_enum": 0,
            "dup_examples": [], "reserved_files": 0, "double_section_sign": 0,
            "xref_only_files": 0, "indented_enum_lines": 0,
            "files_by_lead_enum_count": Counter(),
            "collision_detail": Counter(),
        }
        for path in files(root):
            st["files"] += 1
            try:
                raw = open(path, "rb").read()
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                st.setdefault("undecodable", []).append(path)
                continue
            lines = text.split("\n")
            leads = []
            has_enum = False
            for ln in lines:
                m = HEAD.match(ln)
                if m:
                    st["headings"] += 1
                    st["heading_levels"][len(m.group(1))] += 1
                    if m.group(2) == "§§":
                        st["double_section_sign"] += 1
                    if "[Reserved]" in ln.replace("\\", ""):
                        st["reserved_files"] += 1
                    continue
                if ENUM_CHAIN.match(ln):
                    st["chain_enum_lines"] += 1
                if ENUM_EMPH.match(ln):
                    st["emph_enum_lines"] += 1
                if BOLD_LEAD.match(ln):
                    st["bold_lead_lines"] += 1
                elif ITAL_LEAD.match(ln):
                    st["ital_lead_lines"] += 1
                if re.match(r"^[ \t]+\([A-Za-z0-9]{1,5}\)\s", ln):
                    st["indented_enum_lines"] += 1
                m2 = ENUM_LEAD.match(ln)
                if m2:
                    tok = m2.group("tok")
                    st["lead_enum_lines"] += 1
                    st["enum_kinds"][classify(tok)] += 1
                    leads.append(tok)
                    has_enum = True
            st["files_by_lead_enum_count"][min(len(leads), 20)] += 1
            if not has_enum:
                st["files_with_no_enum"] += 1
                if XREF.search(text):
                    st["xref_only_files"] += 1
            if leads:
                st["first_enum_tok"][leads[0]] += 1
                c = Counter(leads)
                dups = {k: v for k, v in c.items() if v > 1}
                if dups:
                    st["files_with_dup_lead_enum"] += 1
                    for k, v in dups.items():
                        st["collision_detail"][f"{k} x{v}"] += 1
                    if len(st["dup_examples"]) < 8:
                        st["dup_examples"].append((path, dict(sorted(dups.items(), key=lambda x: -x[1])[:6])))
        report[tnum] = st

    for tnum, st in report.items():
        print("=" * 78)
        print(f"TITLE {tnum}   files={st['files']}  headings={st['headings']}")
        print(f"  heading levels        : {dict(st['heading_levels'])}")
        print(f"  '§§' (range) headings : {st['double_section_sign']}")
        print(f"  [Reserved] headings   : {st['reserved_files']}")
        print(f"  lines starting '(x) ' : {st['lead_enum_lines']}")
        print(f"  lines starting '(x)(y)': {st['chain_enum_lines']}")
        print(f"  enumerator in bold/ital at line start: {st['emph_enum_lines']}")
        print(f"  INDENTED enumerator lines            : {st['indented_enum_lines']}")
        print(f"  lines starting '**' (bold)  : {st['bold_lead_lines']}")
        print(f"  lines starting '*'  (italic): {st['ital_lead_lines']}")
        print(f"  enumerator token kinds: {dict(st['enum_kinds'].most_common())}")
        print(f"  first enumerator in file (top 6): {dict(st['first_enum_tok'].most_common(6))}")
        print(f"  files with ZERO leading enumerators: {st['files_with_no_enum']}"
              f"  (of those, {st['xref_only_files']} still say 'paragraph (x)' in prose)")
        print(f"  files where a leading enumerator REPEATS: {st['files_with_dup_lead_enum']}"
              f"  ({100.0*st['files_with_dup_lead_enum']/max(st['files'],1):.1f}% of files)")
        print(f"  most common repeated tokens: {dict(st['collision_detail'].most_common(8))}")
        if st.get("undecodable"):
            print(f"  !! NOT UTF-8 DECODABLE: {st['undecodable'][:5]}")
        print("  repeat examples:")
        for p, d in st["dup_examples"][:5]:
            print(f"    {d}  <- {p}")

if __name__ == "__main__":
    main()
