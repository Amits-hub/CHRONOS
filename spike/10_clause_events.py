#!/usr/bin/env python3
"""spike/10_clause_events.py -- Question C, clause level.

Between consecutive versions of the SAME section, detect:
  RENUMBER : a clause body that is (near-)identical but whose reconstructed
             path changed
  SPLIT    : one old clause whose text is covered by >=2 new clauses
  MERGE    : one new clause whose text is covered by >=2 old clauses

Matching is on word-shingle containment over punctuation/case/whitespace-
normalised text, so it survives the trailing-whitespace churn documented in
spike/09_why_identical.py.

Usage (from CHRONOS root):
  python spike/10_clause_events.py                       # all 3 titles, all files
  python spike/10_clause_events.py --per 400             # cap files per title
  python spike/10_clause_events.py --minwords 12 --cov 0.80
Writes spike/out/clause_events.tsv
"""
import os, re, sys, subprocess
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clauselib as C

REPO = os.environ.get("REPO", "corpus_ecfr")
TITLES = {
    "01": "ecfr/title-01-General-Provisions",
    "17": "ecfr/title-17-Commodity-Securities-Exchanges",
    "34": "ecfr/title-34-Education",
}
NOTE_RE = re.compile(r"^Link to an amendment published at", re.I)
K = 6                                    # shingle width in words


def git(*a):
    r = subprocess.run(["git"] + list(a), capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def history(path):
    out = git("log", "--follow", "--format=@%H\t%s", "--name-only", "--", path)
    res, sha, rel = [], None, None
    for line in out.splitlines():
        if line.startswith("@"):
            a = line[1:].split("\t")
            sha = a[0]; rel = a[1].replace("release: ", "") if len(a) > 1 else "?"
        elif line.strip().endswith(".md") and sha:
            res.append((sha, rel, line.strip())); sha = None
    return res[::-1]


def shingles(norm_text):
    w = norm_text.split()
    if len(w) < K:
        return {" ".join(w)} if w else set()
    return {" ".join(w[i:i + K]) for i in range(len(w) - K + 1)}


def clauses_of(text):
    """[(key, norm_text, shingleset, raw_text)] for enumerated clauses."""
    meta, cl = C.parse_section(text, defs_scope=True)
    out = []
    for c in cl:
        if c["kind"] != "clause" or not c["raw_tok"]:
            continue
        if NOTE_RE.match(c["text"]):
            continue
        n = C.norm_soft(c["text"])
        out.append(((c.get("scope", ""), c["path"]), n, shingles(n), c["text"]))
    return out, meta


def main():
    per = None; minwords = 12; cov = 0.80
    if "--per" in sys.argv:      per = int(sys.argv[sys.argv.index("--per") + 1])
    if "--minwords" in sys.argv: minwords = int(sys.argv[sys.argv.index("--minwords") + 1])
    if "--cov" in sys.argv:      cov = float(sys.argv[sys.argv.index("--cov") + 1])
    outp = os.path.abspath("spike/out/clause_events.tsv")
    os.makedirs(os.path.dirname(outp), exist_ok=True)
    os.chdir(REPO)

    events = []
    stats = Counter()
    for tnum, root in TITLES.items():
        files = [f for f in git("ls-tree", "-r", "--name-only", "HEAD", "--", root).splitlines()
                 if f.endswith(".md")]
        if per: files = files[:per]
        print(f"title {tnum}: {len(files)} files", file=sys.stderr)
        for i, f in enumerate(files):
            if i % 250 == 0:
                print(f"  title {tnum} {i}/{len(files)}  events so far={len(events)}",
                      file=sys.stderr)
            h = history(f)
            if len(h) < 2:
                continue
            stats["files with >=2 versions"] += 1
            vers = []
            for sha, rel, p in h:
                t = git("show", f"{sha}:{p}")
                if t:
                    vers.append((sha, rel, p, t))
            for j in range(1, len(vers)):
                s0, r0, p0, t0 = vers[j - 1]
                s1, r1, p1, t1 = vers[j]
                c0, _ = clauses_of(t0)
                c1, _ = clauses_of(t1)
                if not c0 or not c1:
                    continue
                stats["pairs compared"] += 1
                n0 = {k: (n, sh, raw) for k, n, sh, raw in c0}
                n1 = {k: (n, sh, raw) for k, n, sh, raw in c1}
                norms1 = {n for _, n, _, _ in c1}
                norms0 = {n for _, n, _, _ in c0}
                by_norm1 = defaultdict(list)
                for k, n, sh, raw in c1:
                    by_norm1[n].append(k)
                by_norm0 = defaultdict(list)
                for k, n, sh, raw in c0:
                    by_norm0[n].append(k)

                # ---- RENUMBER: same normalised body, different key
                for n, ks0 in by_norm0.items():
                    if len(n.split()) < minwords:
                        continue
                    ks1 = by_norm1.get(n)
                    if ks1 and set(ks0) != set(ks1):
                        events.append(("RENUMBER", tnum, f, s0, r0, s1, r1,
                                       "|".join(a + ":" + b for a, b in ks0),
                                       "|".join(a + ":" + b for a, b in ks1),
                                       n[:160]))
                        stats["RENUMBER"] += 1

                # ---- SPLIT: old clause gone, its shingles covered by >=2 new clauses
                new_only = [(k, n, sh, raw) for k, n, sh, raw in c1 if n not in norms0]
                for k0, n0t, sh0, raw0 in c0:
                    if n0t in norms1 or len(n0t.split()) < max(minwords, 2 * K):
                        continue
                    hits = []
                    for k1, n1t, sh1, raw1 in new_only:
                        if not sh1:
                            continue
                        inter = len(sh0 & sh1)
                        if inter >= K and inter / len(sh1) >= 0.6:
                            hits.append((k1, inter, len(sh1)))
                    if len(hits) >= 2:
                        covered = len(sh0 & set().union(*[
                            sh for k1, n1t, sh, raw1 in new_only
                            if k1 in {h[0] for h in hits}]))
                        if covered / len(sh0) >= cov:
                            events.append(("SPLIT", tnum, f, s0, r0, s1, r1,
                                           k0[0] + ":" + k0[1],
                                           "|".join(h[0][0] + ":" + h[0][1] for h in hits),
                                           n0t[:160]))
                            stats["SPLIT"] += 1

                # ---- MERGE: new clause whose shingles come from >=2 old clauses
                old_only = [(k, n, sh, raw) for k, n, sh, raw in c0 if n not in norms1]
                for k1, n1t, sh1, raw1 in c1:
                    if n1t in norms0 or len(n1t.split()) < max(minwords, 2 * K):
                        continue
                    hits = []
                    for k0, n0t, sh0, raw0 in old_only:
                        if not sh0:
                            continue
                        inter = len(sh1 & sh0)
                        if inter >= K and inter / len(sh0) >= 0.6:
                            hits.append((k0, inter, len(sh0)))
                    if len(hits) >= 2:
                        covered = len(sh1 & set().union(*[
                            sh for k0, n0t, sh, raw0 in old_only
                            if k0 in {h[0] for h in hits}]))
                        if covered / len(sh1) >= cov:
                            events.append(("MERGE", tnum, f, s0, r0, s1, r1,
                                           "|".join(h[0][0] + ":" + h[0][1] for h in hits),
                                           k1[0] + ":" + k1[1], n1t[:160]))
                            stats["MERGE"] += 1

    with open(outp, "w", encoding="utf-8") as fh:
        fh.write("kind\ttitle\tpath\tsha_old\trel_old\tsha_new\trel_new\told_keys\tnew_keys\tbody\n")
        for e in events:
            fh.write("\t".join(str(x) for x in e) + "\n")
    print("\n" + "=" * 74)
    print("C (clause level) summary")
    print("=" * 74)
    for k, v in stats.most_common():
        print(f"  {k:<28} {v}")
    print(f"\nwrote {outp}  ({len(events)} events)")


if __name__ == "__main__":
    main()
