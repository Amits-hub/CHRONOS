#!/usr/bin/env python3
"""spike/12_corpus.py -- Questions B6 (corpus-wide), D8, D9.

Reads every .md blob at HEAD under the three titles via `git cat-file --batch`
(one process, no checkout) and reports:

  B6  clause length distribution in tokens, over ALL clauses at HEAD
  D8  exact file-revision counts from `git log --name-status -M`, plus the
      clause-count-per-file distribution, so total chunk-versions is a
      multiplication of two measured numbers rather than a guess
  D9  encoding census (strict utf-8 decode, BOM, CRLF, control chars,
      non-ASCII codepoint frequency), file-size census, and counts of the
      specific markdown shapes that break naive parsing

Usage (from CHRONOS root):
  PYTHONIOENCODING=utf-8 python spike/12_corpus.py
  PYTHONIOENCODING=utf-8 python spike/12_corpus.py --skip-d8    # B6/D9 only
Writes spike/out/corpus_sizes.tsv and spike/out/corpus_clausecounts.tsv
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
# a sub-enumerator that appears mid-line, after an italic caption -> invisible to
# a '^'-anchored leading-enumerator regex
MIDLINE_ENUM_RE = re.compile(r"^(?:\([A-Za-z0-9]{1,6}\))*\s*\*[^*]{1,160}\*\s+\([A-Za-z0-9]{1,6}\)\s")
TABLE_RE = re.compile(r"^\s*\|")
IMG_RE = re.compile(r"!\[|<img|\.(gif|png|jpg|jpeg|eps|pdf)\b", re.I)


def git(*a):
    r = subprocess.run(["git"] + list(a), capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def ls_tree(root):
    """[(sha, size, path)] for .md blobs at HEAD."""
    out = git("ls-tree", "-r", "-l", "HEAD", "--", root)
    res = []
    for line in out.splitlines():
        if "\t" not in line:
            continue
        meta, path = line.split("\t", 1)
        parts = meta.split()
        if len(parts) < 4 or parts[1] != "blob" or not path.endswith(".md"):
            continue
        res.append((parts[2], int(parts[3]), path))
    return res


def batch_read(shas, chunk=400):
    """sha -> raw bytes, via `git cat-file --batch`.

    Written in chunks and drained after each chunk: pushing all ~3500 SHAs into
    stdin before reading stdout deadlocks once git's output fills the 64 KB pipe
    buffer while we are still blocked writing.
    """
    out = {}
    for i in range(0, len(shas), chunk):
        part = shas[i:i + chunk]
        p = subprocess.Popen(["git", "cat-file", "--batch"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        p.stdin.write(("\n".join(part) + "\n").encode())
        p.stdin.close()
        f = p.stdout
        for _ in range(len(part)):
            hdr = f.readline()
            if not hdr:
                break
            fields = hdr.decode("utf-8", "replace").split()
            if len(fields) < 3:
                continue
            sha, size = fields[0], int(fields[2])
            body = b""
            while len(body) < size:
                b = f.read(size - len(body))
                if not b:
                    break
                body += b
            out[sha] = body
            f.read(1)                              # trailing newline
        f.close()
        p.wait()
    return out


def pct(v, n):
    return f"{100.0*v/max(n,1):.2f}%"


def qs(v):
    if not v:
        return "-"
    v = sorted(v)
    def q(p): return v[min(len(v) - 1, int(p * len(v)))]
    return (f"min {v[0]}  p25 {q(.25)}  median {q(.5)}  p75 {q(.75)}  "
            f"p95 {q(.95)}  p99 {q(.99)}  max {v[-1]}  mean {statistics.mean(v):.1f}")


def main():
    skip_d8 = "--skip-d8" in sys.argv
    outdir = os.path.abspath("spike/out")
    os.makedirs(outdir, exist_ok=True)
    os.chdir(REPO)

    lens = defaultdict(list)          # title -> clause token counts
    ncl = defaultdict(list)           # title -> clauses per file
    sizes = defaultdict(list)         # title -> blob byte size
    enc = Counter()
    nonascii = Counter()
    haz = Counter()
    biggest = []
    ambig = Counter()
    size_rows, cc_rows = [], []

    for tnum, root in TITLES.items():
        entries = ls_tree(root)
        blobs = batch_read([e[0] for e in entries])
        print(f"title {tnum}: {len(entries)} files, {len(blobs)} blobs read",
              file=sys.stderr, flush=True)
        for fi, (sha, size, path) in enumerate(entries):
            if fi and fi % 500 == 0:
                print(f"  title {tnum} parsed {fi}/{len(entries)}",
                      file=sys.stderr, flush=True)
            raw = blobs.get(sha, b"")
            sizes[tnum].append(size)
            biggest.append((size, path))
            size_rows.append((tnum, size, path))

            # ---------- D9 encoding ----------
            enc["files"] += 1
            if raw.startswith(b"\xef\xbb\xbf"):
                enc["utf-8 BOM"] += 1
            try:
                text = raw.decode("utf-8")
                enc["strict utf-8 OK"] += 1
            except UnicodeDecodeError as e:
                enc["strict utf-8 FAILED"] += 1
                text = raw.decode("utf-8", "replace")
                if enc["strict utf-8 FAILED"] <= 5:
                    print(f"BAD UTF-8: {path}  {e}", file=sys.stderr, flush=True)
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
                if ord(ch) > 127:
                    nonascii[ch] += 1
                elif ord(ch) < 32 and ch not in "\n\r\t":
                    enc["contains C0 control char"] += 1

            # ---------- D9 parsing hazards ----------
            lines = text.split("\n")
            heads = [l for l in lines if C.HEAD_RE.match(l)]
            if len(heads) == 0:
                haz["no '# ... §' section heading at all"] += 1
            if len(heads) > 1:
                haz["MORE THAN ONE section heading in file"] += 1
            base = path.rsplit("/", 1)[-1]
            if " " in base:
                haz["filename contains a space"] += 1
            if re.search(r"§§|\bto\b|\s-\s", " ".join(heads)):
                haz["heading looks like a RANGE (§§ a-b)"] += 1
            for l in lines:
                if MIDLINE_ENUM_RE.match(l):
                    haz["mid-line sub-enumerator after italic caption"] += 1
                    break
            if any(TABLE_RE.match(l) for l in lines):
                haz["contains a markdown table"] += 1
            if IMG_RE.search(text):
                haz["references an image / non-text figure"] += 1
            if any(AUTH_RE.match(l) for l in lines):
                haz["(Authority:...) / Cross Reference paragraph"] += 1
            if NOTE_RE.search(text):
                haz["'Link to an amendment published at' note"] += 1
            if re.search(r"^\\\[", text, re.M):
                haz["escaped-bracket citation footer \\[..\\]"] += 1
            if re.search(r"^#{1,6}\s+(?!§)", text, re.M):
                haz["heading that is NOT a section (no §)"] += 1

            # ---------- B6 clause lengths ----------
            meta, cl = C.parse_section(text, defs_scope=True)
            n = 0
            for c in cl:
                if c["kind"] == "citation":
                    continue
                if NOTE_RE.match(c["text"]):
                    continue
                lens[tnum].append(C.toks(c["text"]))
                n += 1
                ambig[tnum + (" ambiguous" if c["ambiguous"] else " ok")] += 1
            ncl[tnum].append(n)
            cc_rows.append((tnum, n, path))

    with open(os.path.join(outdir, "corpus_sizes.tsv"), "w", encoding="utf-8") as fh:
        fh.write("title\tbytes\tpath\n")
        for r in sorted(size_rows, key=lambda x: -x[1]):
            fh.write("\t".join(str(x) for x in r) + "\n")
    with open(os.path.join(outdir, "corpus_clausecounts.tsv"), "w", encoding="utf-8") as fh:
        fh.write("title\tclauses\tpath\n")
        for r in sorted(cc_rows, key=lambda x: -x[1]):
            fh.write("\t".join(str(x) for x in r) + "\n")

    # =============== report ===============
    print("\n" + "=" * 78)
    print("B6  CLAUSE LENGTH IN WHITESPACE TOKENS -- ALL CLAUSES AT HEAD")
    print("=" * 78)
    allv = []
    for t in TITLES:
        allv += lens[t]
        print(f"  title {t}  n={len(lens[t]):<7} {qs(lens[t])}")
    print(f"  ALL       n={len(allv):<7} {qs(allv)}")
    print("\n  histogram of clause token length (all titles):")
    bins = [(0, 5), (6, 10), (11, 25), (26, 50), (51, 100), (101, 200),
            (201, 400), (401, 800), (801, 10 ** 9)]
    for lo, hi in bins:
        c = sum(1 for x in allv if lo <= x <= hi)
        lbl = f"{lo}-{hi}" if hi < 10 ** 8 else f"{lo}+"
        print(f"    {lbl:<10} {c:>7}  {pct(c,len(allv)):>8}  {'#'*int(60*c/max(len(allv),1))}")

    print("\n  CLAUSES PER SECTION FILE AT HEAD")
    alln = []
    for t in TITLES:
        alln += ncl[t]
        print(f"  title {t}  files={len(ncl[t]):<7} {qs(ncl[t])}")
    print(f"  ALL       files={len(alln):<7} {qs(alln)}")
    print(f"  total clauses at HEAD across 3 titles: {sum(alln)}")
    print("\n  reconstruction confidence (clauses whose dotted path my state "
          "machine had to guess):")
    for t in TITLES:
        ok, am = ambig[t + " ok"], ambig[t + " ambiguous"]
        print(f"    title {t}: {am}/{ok+am} ambiguous = {pct(am, ok+am)}")

    print("\n" + "=" * 78)
    print("D9  ENCODING CENSUS")
    print("=" * 78)
    for k, v in enc.most_common():
        print(f"  {k:<34} {v:>7}  {pct(v, enc['files'])}")
    print("\n  non-ASCII codepoints actually present (count, codepoint, name):")
    for ch, v in nonascii.most_common(40):
        print(f"    {v:>8}  U+{ord(ch):04X}  {unicodedata.name(ch,'?'):<44} {ch!r}")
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
    print("\n  20 largest files:")
    for size, path in sorted(biggest, reverse=True)[:20]:
        print(f"    {size:>9,}  {path}")

    print("\n" + "=" * 78)
    print("D9  PARSING HAZARDS (files affected, out of "
          f"{enc['files']} files at HEAD)")
    print("=" * 78)
    for k, v in haz.most_common():
        print(f"  {v:>6}  {pct(v, enc['files']):>8}  {k}")

    if skip_d8:
        print("\n(D8 skipped)")
        return

    # =============== D8 ===============
    print("\n" + "=" * 78)
    print("D8  FILE-REVISION COUNT (exact, from git log --name-status -M)")
    print("=" * 78)
    st = defaultdict(Counter)
    for tnum, root in TITLES.items():
        out = git("log", "--name-status", "-M", "--find-renames=50%",
                  "--format=@", "--", root)
        for line in out.splitlines():
            if not line or line.startswith("@"):
                continue
            f = line.split("\t")
            code = f[0]
            newp = f[-1]
            if not newp.endswith(".md"):
                continue
            if code.startswith("R"):
                sim = int(code[1:]) if code[1:].isdigit() else 0
                st[tnum]["R (rename)"] += 1
                st[tnum]["R100 pure rename, no content change"] += (sim == 100)
                st[tnum]["R<100 rename WITH content change"] += (sim != 100)
            elif code.startswith("A"):
                st[tnum]["A (added)"] += 1
            elif code.startswith("M"):
                st[tnum]["M (modified)"] += 1
            elif code.startswith("D"):
                st[tnum]["D (deleted)"] += 1
            else:
                st[tnum]["other " + code] += 1
    hdr = ["A (added)", "M (modified)", "R100 pure rename, no content change",
           "R<100 rename WITH content change", "D (deleted)"]
    grand = Counter()
    for t in TITLES:
        print(f"\n  title {t}:")
        for k in hdr:
            print(f"    {k:<40} {st[t][k]:>8}")
            grand[k] += st[t][k]
        cv = st[t]["A (added)"] + st[t]["M (modified)"] + st[t]["R<100 rename WITH content change"]
        print(f"    {'=> CONTENT-BEARING file-versions':<40} {cv:>8}")
        st[t]["content-versions"] = cv
    gcv = sum(st[t]["content-versions"] for t in TITLES)
    print(f"\n  ALL 3 TITLES content-bearing file-versions: {gcv}")
    mean_cl = statistics.mean(alln) if alln else 0
    med_cl = sorted(alln)[len(alln) // 2] if alln else 0
    print(f"\n  clauses per file at HEAD: mean {mean_cl:.2f}, median {med_cl}")
    print(f"  => chunk-versions (mean)   = {gcv} x {mean_cl:.2f} = "
          f"{gcv*mean_cl:,.0f}")
    print(f"  => chunk-versions (median) = {gcv} x {med_cl} = {gcv*med_cl:,.0f}")
    print("  (both numbers are a product of two measured quantities; the "
          "multiplier is HEAD-only, see report caveat)")


if __name__ == "__main__":
    main()
