#!/usr/bin/env python3
"""spike/04_deep.py -- diagnose why path reconstruction produces absurd depths.
Usage: python spike/04_deep.py <title:01|17|34> [minDepth]
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clauselib as C

REPO = os.environ.get("REPO", "corpus_ecfr")
TITLES = {"01": "ecfr/title-01-General-Provisions",
          "17": "ecfr/title-17-Commodity-Securities-Exchanges",
          "34": "ecfr/title-34-Education"}

def md_files(root):
    for dp, _, fns in os.walk(root):
        for fn in sorted(fns):
            if fn.endswith(".md"):
                yield os.path.join(dp, fn).replace("\\", "/")

t = sys.argv[1] if len(sys.argv) > 1 else "17"
mind = int(sys.argv[2]) if len(sys.argv) > 2 else 10
os.chdir(REPO)
worst = []
for path in md_files(TITLES[t]):
    text = open(path, "rb").read().decode("utf-8", "replace")
    meta, cl = C.parse_section(text)
    for c in cl:
        if c["kind"] == "clause" and c["raw_tok"]:
            d = c["path"].count(".") + 1
            if d >= mind:
                worst.append((d, path, c))
worst.sort(key=lambda x: -x[0])
print(f"clauses at depth >= {mind}: {len(worst)}  (files: {len(set(w[1] for w in worst))})")
seen = set()
for d, path, c in worst[:3]:
    if path in seen: continue
    seen.add(path)
    print("=" * 78)
    print(f"depth={d} {path}")
    text = open(path, "rb").read().decode("utf-8", "replace")
    meta, cl2 = C.parse_section(text)
    print(f"HEADING: {meta['heading']}")
    print("--- reconstructed paths, in file order (first 45 enumerated) ---")
    n = 0
    for cc in cl2:
        if cc["kind"] != "clause" or not cc["raw_tok"]:
            continue
        n += 1
        if n > 45: break
        print(f"  raw={cc['raw_tok']:<9} -> {cc['path']:<28} :: {cc['text'][:52]}")
