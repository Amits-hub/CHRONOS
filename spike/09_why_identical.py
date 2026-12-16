#!/usr/bin/env python3
"""spike/09_why_identical.py -- why are so many consecutive version pairs
identical at clause level? Classifies the raw byte diff of each such pair.

Usage (from CHRONOS root):
  python spike/09_why_identical.py spike/out/b5_pilot.tsv [maxpairs]
"""
import os, sys, re, subprocess
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clauselib as C

REPO = os.environ.get("REPO", "corpus_ecfr")
NOTE_RE = re.compile(r"^Link to an amendment published at", re.I)


def git(*a):
    r = subprocess.run(["git"] + list(a), capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def classify(t0, t1):
    if t0 == t1:
        return "blob byte-identical (rename-only commit)"
    l0 = [l for l in t0.split("\n")]
    l1 = [l for l in t1.split("\n")]
    s0 = [l.rstrip() for l in l0 if l.strip()]
    s1 = [l.rstrip() for l in l1 if l.strip()]
    if s0 == s1:
        return "trailing-whitespace / blank-line only"
    n0 = [l for l in s0 if not NOTE_RE.match(l)]
    n1 = [l for l in s1 if not NOTE_RE.match(l)]
    if n0 == n1:
        return "editorial 'Link to an amendment' note only"
    c0 = [l for l in n0 if not C.CITATION_RE.match(l)]
    c1 = [l for l in n1 if not C.CITATION_RE.match(l)]
    if c0 == c1:
        return "source-citation footer only"
    h0 = [l for l in c0 if not C.HEAD_RE.match(l)]
    h1 = [l for l in c1 if not C.HEAD_RE.match(l)]
    if h0 == h1:
        return "section HEADING only (number and/or title)"
    return "other (real body change my clause map missed)"


def main():
    tsv = sys.argv[1] if len(sys.argv) > 1 else "spike/out/b5_pilot.tsv"
    cap = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
    tsv = os.path.abspath(tsv)
    rows = []
    with open(tsv, encoding="utf-8") as fh:
        cols = fh.readline().rstrip("\n").split("\t")
        for line in fh:
            rows.append(dict(zip(cols, line.rstrip("\n").split("\t"))))
    os.chdir(REPO)
    ident = [r for r in rows
             if int(r["keys"]) and int(r["identical"]) == int(r["keys"])]
    print(f"pairs total                     : {len(rows)}")
    print(f"pairs 100% identical at clause  : {len(ident)}")
    cnt = Counter()
    examples = {}
    for r in ident[:cap]:
        p0 = git("show", f"{r['sha_old']}:{r['path']}")
        p1 = git("show", f"{r['sha_new']}:{r['path']}")
        if not p0 or not p1:
            # Path differed at one end (rename). Re-locate by basename, but ONLY
            # within the same title: section numbers repeat across the 50 titles
            # that exist in history, so an unconstrained basename match will
            # happily return a file from a completely different title.
            title = r["path"].split("/")[1]
            def find(sha, base):
                out = git("ls-tree", "-r", "--name-only", sha, "--", "ecfr/" + title)
                hits = [l for l in out.splitlines() if l.endswith("/" + base)]
                return hits[0] if len(hits) == 1 else None
            base = r["path"].rsplit("/", 1)[-1]
            if not p0:
                a = find(r["sha_old"], base)
                p0 = git("show", f"{r['sha_old']}:{a}") if a else ""
            if not p1:
                b = find(r["sha_new"], base)
                p1 = git("show", f"{r['sha_new']}:{b}") if b else ""
        if not p0 or not p1:
            cnt["could not read one side"] += 1
            continue
        k = classify(p0, p1)
        cnt[k] += 1
        if k not in examples:
            examples[k] = (r, p0, p1)
    print("\nwhy the clause map was unchanged:")
    for k, v in cnt.most_common():
        print(f"  {v:5d}  {100.0*v/max(sum(cnt.values()),1):5.1f}%  {k}")
    print("\n--- one worked example per class ---")
    for k, (r, p0, p1) in examples.items():
        print("=" * 74)
        print(f"CLASS: {k}")
        print(f"  {r['path']}")
        print(f"  {r['sha_old'][:10]} (rel {r['rel_old']}) -> "
              f"{r['sha_new'][:10]} (rel {r['rel_new']})")
        d = list(difflines(p0, p1))[:8]
        for line in d:
            print("   " + line[:150])


def difflines(a, b):
    import difflib
    for l in difflib.unified_diff(a.split("\n"), b.split("\n"), lineterm="", n=0):
        if l.startswith(("---", "+++")):
            continue
        yield l


if __name__ == "__main__":
    main()
