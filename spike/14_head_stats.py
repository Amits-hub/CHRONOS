#!/usr/bin/env python3
"""spike/14_head_stats.py -- B6 / D8 / D9 without git cat-file.

12_corpus.py reads every HEAD blob through `git cat-file --batch`, which is very
slow on this blobless partial clone. But titles 1/17/34 are sparse-checked-out,
so every HEAD file is already on disk -- 02_structure.py reads the whole working
tree in seconds. This script does the same:

  B6  clause length distribution in tokens, per title, over ALL clauses at HEAD
      (working tree). Reported BOTH parses: defs_scope on and off.
  D9  encoding census + parsing-hazard census over the working tree.
  D8  exact content-bearing file-version count from `git log --name-status`
      (commit metadata only -- no blob reads), times the measured clause-per-file
      distribution from the B6 pass, to get total chunk-versions as a product of
      two measured numbers. Rename classification (-M) is reported separately and
      is the only git step that is not instantaneous.

Usage (from CHRONOS root):
  PYTHONIOENCODING=utf-8 python spike/14_head_stats.py
  PYTHONIOENCODING=utf-8 python spike/14_head_stats.py --skip-d8
Writes spike/out/head_clausecounts.tsv
"""
import os, re, sys, subprocess, statistics, unicodedata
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
AUTH_RE = re.compile(r"^\(?(Authority|Secretary's Authority|Cross Reference)", re.I)
MIDLINE_ENUM_RE = re.compile(r"^(?:\([A-Za-z0-9]{1,6}\))*\s*\*[^*]{1,160}\*\s+\([A-Za-z0-9]{1,6}\)\s")
TABLE_RE = re.compile(r"^\s*\|")
IMG_RE = re.compile(r"!\[|<img|\.(gif|png|jpg|jpeg|eps|pdf)\b", re.I)


def git(*a):
    r = subprocess.run(["git"] + list(a), capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def walk(root):
    for dp, _, fns in os.walk(root):
        for fn in sorted(fns):
            if fn.endswith(".md"):
                yield os.path.join(dp, fn).replace("\\", "/")


def qs(v):
    if not v:
        return "-"
    v = sorted(v)
    def q(p): return v[min(len(v) - 1, int(p * len(v)))]
    return (f"min {v[0]}  p25 {q(.25)}  median {q(.5)}  p75 {q(.75)}  "
            f"p95 {q(.95)}  p99 {q(.99)}  max {v[-1]}  mean {statistics.mean(v):.1f}")


def pct(v, n):
    return f"{100.0*v/max(n,1):.2f}%"


def main():
    skip_d8 = "--skip-d8" in sys.argv
    outdir = os.path.abspath("spike/out")
    os.makedirs(outdir, exist_ok=True)
    os.chdir(REPO)

    lens_on = defaultdict(list)      # title -> clause token counts, defs_scope=True
    lens_off = defaultdict(list)     # title -> clause token counts, defs_scope=False
    ncl = defaultdict(list)          # title -> clauses per file (defs_scope=True)
    sizes = defaultdict(list)
    enc = Counter()
    nonascii = Counter()
    haz = Counter()
    ambig = Counter()
    depth_on = defaultdict(int)      # max depth per parse mode
    depth_off = defaultdict(int)
    biggest = []
    cc_rows = []

    for tnum, root in TITLES.items():
        nf = 0
        for path in walk(root):
            nf += 1
            raw = open(path, "rb").read()
            size = len(raw)
            sizes[tnum].append(size)
            biggest.append((size, path))

            # ---- D9 encoding ----
            enc["files"] += 1
            if raw.startswith(b"\xef\xbb\xbf"):
                enc["utf-8 BOM"] += 1
            try:
                text = raw.decode("utf-8"); enc["strict utf-8 OK"] += 1
            except UnicodeDecodeError:
                enc["strict utf-8 FAILED"] += 1
                text = raw.decode("utf-8", "replace")
            if b"\r\n" in raw:
                enc["contains CRLF"] += 1
            if b"\r" in raw.replace(b"\r\n", b""):
                enc["contains bare CR"] += 1
            if raw and not raw.endswith(b"\n"):
                enc["no trailing newline"] += 1
            if b"\t" in raw:
                enc["contains TAB"] += 1
            if not raw.strip():
                enc["EMPTY file"] += 1
            for ch in text:
                o = ord(ch)
                if o > 127:
                    nonascii[ch] += 1
                elif o < 32 and ch not in "\n\r\t":
                    enc["contains C0 control char"] += 1

            # ---- D9 hazards ----
            lines = text.split("\n")
            heads = [l for l in lines if C.HEAD_RE.match(l)]
            if len(heads) == 0:
                haz["no section heading at all"] += 1
            if len(heads) > 1:
                haz["MORE THAN ONE section heading in file"] += 1
            if " " in path.rsplit("/", 1)[-1]:
                haz["filename contains a space"] += 1
            if re.search(r"§§|\bto\b|\s-\s", " ".join(heads)):
                haz["heading looks like a RANGE"] += 1
            if any(MIDLINE_ENUM_RE.match(l) for l in lines):
                haz["mid-line sub-enumerator after italic caption"] += 1
            if any(TABLE_RE.match(l) for l in lines):
                haz["contains a markdown table"] += 1
            if IMG_RE.search(text):
                haz["references an image / figure"] += 1
            if any(AUTH_RE.match(l) for l in lines):
                haz["(Authority:) / Cross Reference paragraph"] += 1
            if NOTE_RE.search(text):
                haz["'Link to an amendment' note"] += 1
            if re.search(r"^\\\[", text, re.M):
                haz["escaped-bracket citation footer"] += 1
            if re.search(r"^#{1,6}\s+(?!§)", text, re.M):
                haz["heading that is NOT a section (no §)"] += 1

            # ---- B6 clause lengths, BOTH parses ----
            for mode, lens, dmax in ((True, lens_on, depth_on), (False, lens_off, depth_off)):
                meta, cl = C.parse_section(text, defs_scope=mode)
                n = 0
                for c in cl:
                    if c["kind"] == "citation" or NOTE_RE.match(c["text"]):
                        continue
                    lens[tnum].append(C.toks(c["text"]))
                    if mode:
                        n += 1
                        ambig[tnum + (" amb" if c["ambiguous"] else " ok")] += 1
                    d = c["path"].count(".") + 1 if c["path"] and c["kind"] == "clause" else 0
                    if d > dmax[tnum]:
                        dmax[tnum] = d
                if mode:
                    ncl[tnum].append(n)
                    cc_rows.append((tnum, n, path))
        print(f"title {tnum}: {nf} files read from working tree", file=sys.stderr, flush=True)

    with open(os.path.join(outdir, "head_clausecounts.tsv"), "w", encoding="utf-8") as fh:
        fh.write("title\tclauses\tpath\n")
        for r in sorted(cc_rows, key=lambda x: -x[1]):
            fh.write("\t".join(str(x) for x in r) + "\n")

    print("\n" + "=" * 78)
    print("B6  CLAUSE LENGTH IN WHITESPACE TOKENS -- ALL CLAUSES AT HEAD (working tree)")
    print("=" * 78)
    for label, lens in (("defs_scope=ON ", lens_on), ("defs_scope=OFF", lens_off)):
        print(f"\n  [{label}]")
        allv = []
        for t in TITLES:
            allv += lens[t]
            print(f"    title {t}  n={len(lens[t]):<7} {qs(lens[t])}")
        print(f"    ALL       n={len(allv):<7} {qs(allv)}")

    print("\n  max reconstructed depth (levels): "
          + "  ".join(f"t{t} on={depth_on[t]}/off={depth_off[t]}" for t in TITLES))
    print("\n  CLAUSES PER SECTION FILE AT HEAD (defs_scope=ON)")
    alln = []
    for t in TITLES:
        alln += ncl[t]
        print(f"    title {t}  files={len(ncl[t]):<6} {qs(ncl[t])}")
    print(f"    ALL       files={len(alln):<6} {qs(alln)}")
    print(f"    total clauses at HEAD across 3 titles: {sum(alln)}")
    print("\n  reconstruction confidence (ambiguous placements, defs_scope=ON):")
    for t in TITLES:
        ok, am = ambig[t + " ok"], ambig[t + " amb"]
        print(f"    title {t}: {am}/{ok+am} ambiguous = {pct(am, ok+am)}")

    print("\n" + "=" * 78)
    print("D9  ENCODING CENSUS")
    print("=" * 78)
    for k, v in enc.most_common():
        print(f"  {k:<34} {v:>7}  {pct(v, enc['files'])}")
    print("\n  non-ASCII codepoints present (count, codepoint, name):")
    for ch, v in nonascii.most_common(30):
        print(f"    {v:>8}  U+{ord(ch):04X}  {unicodedata.name(ch,'?'):<40} {ch!r}")
    print(f"  distinct non-ASCII codepoints: {len(nonascii)}")

    print("\n" + "=" * 78)
    print("D9  FILE SIZE CENSUS (bytes at HEAD)")
    print("=" * 78)
    alls = []
    for t in TITLES:
        alls += sizes[t]
        print(f"  title {t}  {qs(sizes[t])}")
    print(f"  ALL       {qs(alls)}")
    print(f"  total bytes: {sum(alls):,}")
    print("\n  10 largest files:")
    for size, path in sorted(biggest, reverse=True)[:10]:
        print(f"    {size:>9,}  {path}")

    print("\n" + "=" * 78)
    print(f"D9  PARSING HAZARDS (files affected, of {enc['files']} files at HEAD)")
    print("=" * 78)
    for k, v in haz.most_common():
        print(f"  {v:>6}  {pct(v, enc['files']):>8}  {k}")

    if skip_d8:
        print("\n(D8 skipped)")
        return

    print("\n" + "=" * 78)
    print("D8  FILE-REVISION COUNT (from git log --name-status -M, commit metadata)")
    print("=" * 78)
    st = defaultdict(Counter)
    for tnum, root in TITLES.items():
        out = git("log", "--name-status", "-M", "--find-renames=50%",
                  "--format=%H", "--", root)
        for line in out.splitlines():
            if "\t" not in line:      # commit-SHA marker or blank line
                continue
            f = line.split("\t")
            code = f[0]
            if not f[-1].endswith(".md"):
                continue
            if code.startswith("R"):
                sim = int(code[1:]) if code[1:].isdigit() else 0
                st[tnum]["R (rename)"] += 1
                st[tnum]["R100 pure rename"] += (sim == 100)
                st[tnum]["R<100 rename+content"] += (sim != 100)
            elif code.startswith("A"):
                st[tnum]["A (added)"] += 1
            elif code.startswith("M"):
                st[tnum]["M (modified)"] += 1
            elif code.startswith("D"):
                st[tnum]["D (deleted)"] += 1
        print(f"  title {tnum} git log parsed", file=sys.stderr, flush=True)
    hdr = ["A (added)", "M (modified)", "R100 pure rename",
           "R<100 rename+content", "D (deleted)"]
    for t in TITLES:
        print(f"\n  title {t}:")
        for k in hdr:
            print(f"    {k:<28} {st[t][k]:>8}")
        cv = st[t]["A (added)"] + st[t]["M (modified)"] + st[t]["R<100 rename+content"]
        st[t]["content-versions"] = cv
        print(f"    {'=> CONTENT-BEARING versions':<28} {cv:>8}")
    gcv = sum(st[t]["content-versions"] for t in TITLES)
    mean_cl = statistics.mean(alln) if alln else 0
    med_cl = sorted(alln)[len(alln) // 2] if alln else 0
    print(f"\n  ALL 3 TITLES content-bearing file-versions: {gcv}")
    print(f"  clauses per file at HEAD: mean {mean_cl:.2f}, median {med_cl}")
    print(f"  => chunk-versions (mean product)   = {gcv} x {mean_cl:.2f} = {gcv*mean_cl:,.0f}")
    print(f"  => chunk-versions (median product) = {gcv} x {med_cl} = {gcv*med_cl:,.0f}")
    print("  (HEAD clause-per-file multiplier; see report caveat)")


if __name__ == "__main__":
    main()
