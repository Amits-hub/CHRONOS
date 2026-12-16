#!/usr/bin/env python3
"""spike/08_versions.py -- Question B5/B6: clause-level change statistics
between consecutive versions, and clause length distribution.

Sampling: every section file at HEAD is a candidate; a section is included if
`git log --follow` reports >= MINVER commits touching it. Sections are taken in
a deterministic stride across each title so the sample is spread over parts
rather than clustered at the top of the tree.

Alignment key for a clause = (definition scope, reconstructed dotted path).
Buckets per consecutive version pair, over the UNION of keys:
  identical    byte-identical clause text
  cosmetic     differs only in whitespace / casing / punctuation
  reworded     same key, text differs beyond cosmetic
  added        key present in new version only
  removed      key present in old version only

Usage (from CHRONOS root):
  python spike/08_versions.py                 # default: 60 per title, minver 3
  python spike/08_versions.py --per 90 --minver 3 --out spike/out/b5
Writes <out>.tsv (per-pair rows) and <out>.sections.tsv, prints the summary.
"""
import os, re, sys, subprocess, statistics, json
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


def git(*a):
    r = subprocess.run(["git"] + list(a), capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def history(path):
    """[(sha, reldate, path_at_that_commit)] newest-first, following renames."""
    out = git("log", "--follow", "--format=@%H\t%s", "--name-only", "--", path)
    res, sha, rel = [], None, None
    for line in out.splitlines():
        if line.startswith("@"):
            a = line[1:].split("\t")
            sha = a[0]
            rel = a[1].replace("release: ", "") if len(a) > 1 else "?"
        elif line.strip().endswith(".md") and sha:
            res.append((sha, rel, line.strip()))
            sha = None
    return res


def clause_map(text):
    """(scope, path) -> clause text, for enumerated clauses + preamble."""
    meta, cl = C.parse_section(text, defs_scope=True)
    m = {}
    notes = 0
    for c in cl:
        if c["kind"] == "citation":
            continue
        if NOTE_RE.match(c["text"]):
            notes += 1
            continue
        if c["kind"] == "clause" and c["raw_tok"]:
            key = (c.get("scope", ""), c["path"])
        elif c["kind"] == "preamble":
            key = ("", "__preamble__%d" % c["line"])
        elif c["kind"] == "defterm":
            key = (c.get("scope", ""), "__defterm__")
        else:
            key = (c.get("scope", ""), c["path"] or "__body__%d" % c["line"])
        # collisions: suffix so both survive as distinct keys
        base = key
        i = 2
        while key in m:
            key = (base[0], f"{base[1]}#{i}")
            i += 1
        m[key] = c["text"]
    return m, meta, notes


def bucket(old_t, new_t):
    if old_t == new_t:
        return "identical"
    if C.norm_soft(old_t) == C.norm_soft(new_t):
        return "cosmetic"
    return "reworded"


def main():
    per = 60
    minver = 3
    outbase = "spike/out/b5"
    if "--per" in sys.argv:
        per = int(sys.argv[sys.argv.index("--per") + 1])
    if "--minver" in sys.argv:
        minver = int(sys.argv[sys.argv.index("--minver") + 1])
    if "--out" in sys.argv:
        outbase = sys.argv[sys.argv.index("--out") + 1]
    outbase = os.path.abspath(outbase)
    os.makedirs(os.path.dirname(outbase), exist_ok=True)
    os.chdir(REPO)

    pair_rows = []
    sec_rows = []
    agg = Counter()
    agg_by_title = defaultdict(Counter)
    lens = defaultdict(list)          # title -> clause token counts (HEAD version)
    note_churn = Counter()
    skipped = Counter()

    for tnum, root in TITLES.items():
        files = [f for f in git("ls-tree", "-r", "--name-only", "HEAD", "--", root).splitlines()
                 if f.endswith(".md")]
        # deterministic stride so the sample spreads across parts
        picked = []
        stride = max(1, len(files) // (per * 3))
        for f in files[::stride]:
            h = history(f)
            if len(h) >= minver:
                picked.append((f, h))
            if len(picked) >= per:
                break
        print(f"title {tnum}: scanned stride={stride} -> {len(picked)} sections "
              f"with >={minver} versions", file=sys.stderr)
        for f, h in picked:
            h = h[::-1]                      # oldest first
            versions = []
            for sha, rel, p in h:
                t = git("show", f"{sha}:{p}")
                if not t:
                    skipped["unreadable blob"] += 1
                    continue
                versions.append((sha, rel, p, t))
            if len(versions) < 2:
                skipped["fewer than 2 readable versions"] += 1
                continue
            sec_rows.append((tnum, f, len(versions), versions[0][1], versions[-1][1]))
            for i in range(1, len(versions)):
                (s0, r0, p0, t0) = versions[i - 1]
                (s1, r1, p1, t1) = versions[i]
                m0, meta0, n0 = clause_map(t0)
                m1, meta1, n1 = clause_map(t1)
                if n0 != n1:
                    note_churn[tnum] += 1
                keys = set(m0) | set(m1)
                b = Counter()
                for k in keys:
                    if k in m0 and k in m1:
                        b[bucket(m0[k], m1[k])] += 1
                    elif k in m1:
                        b["added"] += 1
                    else:
                        b["removed"] += 1
                tot = sum(b.values())
                if tot == 0:
                    continue
                agg.update(b); agg["__pairs__"] += 1; agg["__keys__"] += tot
                agg_by_title[tnum].update(b)
                agg_by_title[tnum]["__pairs__"] += 1
                agg_by_title[tnum]["__keys__"] += tot
                pair_rows.append(dict(
                    title=tnum, path=f, sha_old=s0, sha_new=s1, rel_old=r0, rel_new=r1,
                    renamed=int(p0 != p1), keys=tot,
                    **{k: b[k] for k in ("identical", "cosmetic", "reworded", "added", "removed")}))
            # B6 length distribution from the newest version
            mlast, _, _ = clause_map(versions[-1][3])
            for v in mlast.values():
                lens[tnum].append(C.toks(v))

    # ---- write raw rows
    with open(outbase + ".tsv", "w", encoding="utf-8") as fh:
        cols = ["title", "path", "sha_old", "sha_new", "rel_old", "rel_new",
                "renamed", "keys", "identical", "cosmetic", "reworded", "added", "removed"]
        fh.write("\t".join(cols) + "\n")
        for r in pair_rows:
            fh.write("\t".join(str(r[c]) for c in cols) + "\n")
    with open(outbase + ".sections.tsv", "w", encoding="utf-8") as fh:
        fh.write("title\tpath\tversions\tfirst_release\tlast_release\n")
        for r in sec_rows:
            fh.write("\t".join(str(x) for x in r) + "\n")

    # ---- report
    B = ("identical", "cosmetic", "reworded", "added", "removed")
    print("\n" + "=" * 78)
    print("B5  CLAUSE-LEVEL CHANGE BETWEEN CONSECUTIVE VERSIONS")
    print("=" * 78)
    print(f"sections sampled        : {len(sec_rows)}  (>= {minver} versions each)")
    print(f"consecutive pairs       : {agg['__pairs__']}")
    print(f"clause keys compared    : {agg['__keys__']}")
    print(f"pairs where the file path changed (rename): "
          f"{sum(r['renamed'] for r in pair_rows)}")
    print()
    print(f"{'bucket':<12}{'count':>10}{'% of keys':>12}")
    for k in B:
        print(f"{k:<12}{agg[k]:>10}{100.0*agg[k]/max(agg['__keys__'],1):>11.2f}%")
    print()
    print("per title:")
    hdr = f"{'title':<7}{'pairs':>7}{'keys':>9}" + "".join(f"{k[:9]:>11}" for k in B)
    print(hdr)
    for t in TITLES:
        a = agg_by_title[t]
        if not a["__keys__"]:
            print(f"{t:<7}{'--- no pairs collected ---'}")
            continue
        row = f"{t:<7}{a['__pairs__']:>7}{a['__keys__']:>9}"
        row += "".join(f"{100.0*a[k]/a['__keys__']:>10.2f}%" for k in B)
        print(row)
    print()
    print("distribution ACROSS PAIRS of '% identical' (each pair one observation):")
    fr = sorted(100.0 * r["identical"] / r["keys"] for r in pair_rows if r["keys"])
    if fr:
        def q(p): return fr[min(len(fr) - 1, int(p * len(fr)))]
        print(f"  min {fr[0]:.1f}  p25 {q(.25):.1f}  median {q(.5):.1f}  "
              f"p75 {q(.75):.1f}  p95 {q(.95):.1f}  max {fr[-1]:.1f}")
        print(f"  pairs that were 100% identical at clause level: "
              f"{sum(1 for x in fr if x >= 99.999)} / {len(fr)}")
    print()
    print("editorial-note churn ('Link to an amendment published at ...' "
          "appears/disappears): pairs affected per title:", dict(note_churn))
    if skipped:
        print("SKIPPED:", dict(skipped))

    print("\n" + "=" * 78)
    print("B6  CLAUSE LENGTH IN WHITESPACE TOKENS (newest sampled version)")
    print("=" * 78)
    print(f"{'title':<7}{'n':>8}{'min':>6}{'median':>8}{'p95':>8}{'max':>8}{'mean':>8}")
    allv = []
    for t in TITLES:
        v = sorted(lens[t]); allv += v
        if not v:
            continue
        print(f"{t:<7}{len(v):>8}{v[0]:>6}{v[len(v)//2]:>8}"
              f"{v[int(.95*len(v))]:>8}{v[-1]:>8}{statistics.mean(v):>8.1f}")
    allv.sort()
    if allv:
        print(f"{'ALL':<7}{len(allv):>8}{allv[0]:>6}{allv[len(allv)//2]:>8}"
              f"{allv[int(.95*len(allv))]:>8}{allv[-1]:>8}{statistics.mean(allv):>8.1f}")
    print(f"\nwrote {outbase}.tsv and {outbase}.sections.tsv")


if __name__ == "__main__":
    main()
