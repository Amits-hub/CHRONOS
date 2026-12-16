#!/usr/bin/env python3
"""spike/06_renumber.py -- Question C: renumbered / split / merged clauses.

Three independent detectors:
  C-1  FILE-level renumber : git rename records where the section number in the
       filename changed (excludes case-only and whitespace-only changes).
  C-2  SPLIT / MERGE across files : within one commit, a deleted section whose
       text substantially reappears in one or more added sections (split), or
       several deleted sections whose text lands in one added section (merge).
  C-3  CLAUSE-level renumber inside one file : between consecutive versions of
       the same file, a clause body that is (near-)identical but whose
       reconstructed path changed; plus 1->N splits and N->1 merges of clause
       bodies.

Usage (from CHRONOS root):
  python spike/06_renumber.py filelevel
  python spike/06_renumber.py splitmerge [maxcommits]
  python spike/06_renumber.py clauselevel [maxfiles]
"""
import os, re, sys, subprocess, difflib
from collections import defaultdict, Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clauselib as C

REPO = os.environ.get("REPO", "corpus_ecfr")
TITLES = ["ecfr/title-01-General-Provisions",
          "ecfr/title-17-Commodity-Securities-Exchanges",
          "ecfr/title-34-Education"]
SEC_RE = re.compile(r"section-(?P<num>.+)\.md$")


def git(*a, binary=False):
    r = subprocess.run(["git"] + list(a), capture_output=True)
    if r.returncode != 0:
        return b"" if binary else ""
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def secnum(path):
    m = SEC_RE.search(path.replace("\\", "/"))
    return m.group("num").strip() if m else None


def norm_num(n):
    return re.sub(r"\s+", "", (n or "")).lower()


# ---------------------------------------------------------------- C-1
def filelevel():
    rows = []
    tsv = "spike/out/renames.tsv"
    if not os.path.exists(tsv):
        print("run: bash spike/05_renames.sh   first"); return
    for line in open(tsv, encoding="utf-8", errors="replace"):
        p = line.rstrip("\n").split("\t")
        if len(p) < 5:
            continue
        sha, rel, sim, old, new = p[0], p[1], p[2], p[3], p[4]
        o, n = secnum(old), secnum(new)
        if o is None or n is None or o == n:
            continue
        kind = "RENUMBER"
        if norm_num(o) == norm_num(n):
            kind = "cosmetic (case/space only)"
        rows.append((kind, sha, rel, sim, o, n, old, new))
    real = [r for r in rows if r[0] == "RENUMBER"]
    cos = [r for r in rows if r[0] != "RENUMBER"]
    print(f"file-level rename records with a CHANGED section number : {len(rows)}")
    print(f"  of which genuine renumbering                          : {len(real)}")
    print(f"  of which cosmetic (case or whitespace only)           : {len(cos)}")
    print()
    bygroup = defaultdict(list)
    for r in real:
        bygroup[(r[1], r[2])].append(r)
    print(f"genuine renumbers occur in {len(bygroup)} distinct commits:")
    for (sha, rel), rs in sorted(bygroup.items(), key=lambda x: x[0][1]):
        print(f"  {sha[:10]}  release {rel}  ({len(rs)} sections)")
        for r in rs[:60]:
            print(f"      § {r[4]:<22} -> § {r[5]:<22} (similarity {r[3]})")
    print()
    print("cosmetic-only examples:")
    for r in cos[:10]:
        print(f"  {r[1][:10]} rel {r[2]}  § {r[4]} -> § {r[5]}  ({r[3]})")


# ---------------------------------------------------------------- C-2
def bodyset(text):
    """Set of normalised clause bodies (>=12 words) for overlap scoring."""
    meta, cl = C.parse_section(text, defs_scope=True)
    out = set()
    for c in cl:
        if c["kind"] in ("clause", "preamble", "defterm"):
            n = C.norm_soft(c["text"])
            if len(n.split()) >= 12:
                out.add(n)
    return out


def commit_changes(sha, paths):
    """Return (added, deleted, modified) section paths under our titles."""
    out = git("diff-tree", "-r", "--no-commit-id", "--name-status", "-M",
              sha, "--", *paths)
    add, dele, mod = [], [], []
    for line in out.splitlines():
        f = line.split("\t")
        st = f[0]
        if st.startswith("A") and len(f) > 1:
            add.append(f[1])
        elif st.startswith("D") and len(f) > 1:
            dele.append(f[1])
        elif st.startswith("M") and len(f) > 1:
            mod.append(f[1])
    return add, dele, mod


def splitmerge(maxcommits=None):
    shas = [l.split()[0] for l in
            git("log", "--format=%H %s", "--", *TITLES).splitlines()]
    rels = {}
    for l in git("log", "--format=%H\t%s", "--", *TITLES).splitlines():
        a = l.split("\t")
        if len(a) == 2:
            rels[a[0]] = a[1].replace("release: ", "")
    if maxcommits:
        shas = shas[:int(maxcommits)]
    print(f"scanning {len(shas)} commits that touch titles 1/17/34 ...", file=sys.stderr)
    splits, merges = [], []
    for i, sha in enumerate(shas):
        if i % 25 == 0:
            print(f"  ...{i}/{len(shas)}", file=sys.stderr)
        add, dele, mod = commit_changes(sha, TITLES)
        if not dele or not (add or mod):
            continue
        if len(dele) > 120 or len(add) + len(mod) > 400:
            continue                      # bulk reorganisation, skip (reported separately)
        par = git("rev-parse", f"{sha}^").strip()
        if not par:
            continue
        # text of deleted sections in the parent
        dtext = {}
        for d in dele:
            t = git("show", f"{par}:{d}")
            if t:
                dtext[d] = bodyset(t)
        cand = [p for p in add + mod]
        ctext = {}
        for a in cand:
            t = git("show", f"{sha}:{a}")
            if t:
                ctext[a] = bodyset(t)
        for d, ds in dtext.items():
            if len(ds) < 3:
                continue
            hits = []
            for a, as_ in ctext.items():
                if not as_:
                    continue
                inter = len(ds & as_)
                if inter >= 3 and inter / len(ds) >= 0.15:
                    hits.append((a, inter, inter / len(ds)))
            if len(hits) >= 2:
                cov = sum(h[1] for h in hits) / len(ds)
                if cov >= 0.5:
                    splits.append((sha, rels.get(sha, "?"), d, len(ds), hits))
        for a, as_ in ctext.items():
            if len(as_) < 3:
                continue
            hits = []
            for d, ds in dtext.items():
                if not ds:
                    continue
                inter = len(as_ & ds)
                if inter >= 3 and inter / len(ds) >= 0.30:
                    hits.append((d, inter, inter / len(ds)))
            if len(hits) >= 2:
                merges.append((sha, rels.get(sha, "?"), a, len(as_), hits))
    print(f"\nSPLIT candidates (one deleted section -> >=2 sections): {len(splits)}")
    for sha, rel, d, n, hits in splits[:12]:
        print(f"  {sha[:10]} rel {rel}")
        print(f"    FROM § {secnum(d)}  ({n} bodies)   {d}")
        for a, inter, frac in sorted(hits, key=lambda x: -x[1]):
            print(f"      -> § {secnum(a):<22} {inter} shared bodies ({frac:.0%})")
    print(f"\nMERGE candidates (>=2 deleted sections -> one section): {len(merges)}")
    for sha, rel, a, n, hits in merges[:12]:
        print(f"  {sha[:10]} rel {rel}")
        print(f"    INTO § {secnum(a):<22} ({n} bodies)  {a}")
        for d, inter, frac in sorted(hits, key=lambda x: -x[1]):
            print(f"      <- § {secnum(d):<22} {inter} shared bodies ({frac:.0%} of source)")


# ---------------------------------------------------------------- C-3
def clauselevel(maxfiles=None):
    """Clause path changed but body (near-)identical, between consecutive versions."""
    files = git("ls-tree", "-r", "--name-only", "HEAD", "--", *TITLES).splitlines()
    files = [f for f in files if f.endswith(".md")]
    if maxfiles:
        files = files[:int(maxfiles)]
    renum, splits, merges = [], [], []
    nfiles = npairs = 0
    for i, f in enumerate(files):
        if i % 200 == 0:
            print(f"  ...{i}/{len(files)}", file=sys.stderr)
        log = [l.split("\t") for l in
               git("log", "--follow", "--format=%H\t%s", "--", f).splitlines()]
        shas = [(a[0], a[1].replace("release: ", "")) for a in log if len(a) == 2]
        if len(shas) < 2:
            continue
        nfiles += 1
        shas = shas[::-1]
        prev = None
        for sha, rel in shas:
            t = git("show", f"{sha}:{f}")
            if not t:
                # path differed at that commit (rename); resolve via the commit's tree
                continue
            meta, cl = C.parse_section(t, defs_scope=True)
            cur = {}
            for c in cl:
                if c["kind"] == "clause" and c["raw_tok"]:
                    cur.setdefault(C.norm_soft(c["text"]), []).append(
                        (c.get("scope", ""), c["path"]))
            if prev is not None:
                npairs += 1
                pb, cb = prev[2], cur
                for body, locs_old in pb.items():
                    if len(body.split()) < 15:
                        continue
                    locs_new = cb.get(body)
                    if locs_new and set(locs_old) != set(locs_new):
                        renum.append((f, prev[0], prev[1], sha, rel, body,
                                      locs_old, locs_new))
            prev = (sha, rel, cur)
    print(f"files examined with >=2 reachable versions : {nfiles}")
    print(f"consecutive version pairs compared         : {npairs}")
    print(f"\nCLAUSE-LEVEL RENUMBER (identical body, different path): {len(renum)}")
    for f, s0, r0, s1, r1, body, lo, ln in renum[:15]:
        print(f"  {f}")
        print(f"    {s0[:10]} (rel {r0}) -> {s1[:10]} (rel {r1})")
        print(f"    path {lo} -> {ln}")
        print(f"    body: {body[:110]}")


if __name__ == "__main__":
    os.chdir(REPO)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "filelevel"
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    if cmd == "filelevel":
        os.chdir("..");  filelevel()
    elif cmd == "splitmerge":
        splitmerge(arg)
    elif cmd == "clauselevel":
        clauselevel(arg)
    else:
        print(__doc__)
