#!/usr/bin/env python3
"""spike/13_verify_events.py -- exhaustively verify the clause-level event
candidates emitted by 10_clause_events.py against the RAW markdown enumerators.

The candidates in spike/out/clause_events.tsv are matched on *reconstructed*
dotted paths, which are a guess wherever the hierarchy is ambiguous (roman
i/v/x, italic-*Term.* scope resets). This script re-reads both blobs for every
(path, sha_old, sha_new) pair that produced an event and re-derives the event
from the LITERAL leading enumerator chain (raw_tok) that a human sees in the
source, so each candidate can be labelled:

  RENUMBER  CONFIRMED       literal enumerator label actually changed
            FALSE_POSITIVE  identical literal label; only the reconstructed
                            dotted path moved (scope drift / roman artifact)
  SPLIT/MERGE
            CONFIRMED       one source paragraph really became >=2 (or v.v.)
                            distinct literal-enumerator paragraphs, text covered
            FALSE_POSITIVE  the "parts" carry a pseudo-scope that is not a real
                            italic definition term, or the same literal label,
                            i.e. an artifact of scope/roman reconstruction

Nothing here trusts the reconstructed path; it is evidence-first. Every verdict
is printed with the raw enumerator strings so it can be checked by eye.

Usage (from CHRONOS root):
  PYTHONIOENCODING=utf-8 python spike/13_verify_events.py
  PYTHONIOENCODING=utf-8 python spike/13_verify_events.py --show   # dump raw
Writes spike/out/events_verified.tsv
"""
import os, re, sys, subprocess
from collections import defaultdict, Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clauselib as C

REPO = os.environ.get("REPO", "corpus_ecfr")
EVENTS = os.path.abspath("spike/out/clause_events.tsv")
OUT = os.path.abspath("spike/out/events_verified.tsv")
SHOW = "--show" in sys.argv


def git(*a):
    r = subprocess.run(["git"] + list(a), capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def resolve(sha, path):
    """Read blob at sha, following the file to its path at that commit."""
    t = git("show", f"{sha}:{path}")
    if t:
        return path, t
    title = path.split("/")[1]
    base = path.rsplit("/", 1)[-1]
    hits = [l for l in git("ls-tree", "-r", "--name-only", sha, "--",
                           "ecfr/" + title).splitlines() if l.endswith("/" + base)]
    if len(hits) == 1:
        return hits[0], git("show", f"{sha}:{hits[0]}")
    return None, ""


def clause_index(text):
    """Parse WITH the *Term.* rule (defs_scope=True), matching 10_clause_events.

    Returns (by_body, by_key) where
      by_body: norm_soft(text) -> [(raw_tok, recon_path, scope, ambiguous, text)]
      by_key : (scope, recon_path) -> (raw_tok, ambiguous, text)  (last wins)
    """
    meta, cl = C.parse_section(text, defs_scope=True)
    by_body = defaultdict(list)
    by_key = {}
    for c in cl:
        if c["kind"] != "clause" or not c["raw_tok"]:
            continue
        rec = (c["raw_tok"], c["path"], c.get("scope", ""), c["ambiguous"], c["text"])
        by_body[C.norm_soft(c["text"])].append(rec)
        by_key[(c.get("scope", ""), c["path"])] = (c["raw_tok"], c["ambiguous"], c["text"])
    return by_body, by_key


def split_key(k):
    """'scope:path' as written by 10 (a + ':' + b); path has no ':'."""
    scope, _, path = k.rpartition(":")
    return (scope, path)


def find(idx, body):
    """Match an event body (norm_soft, truncated 160) to clauses in a version."""
    hits = []
    for n, lst in idx.items():
        if n == body or n.startswith(body) or body.startswith(n[:160]):
            hits += lst
    return hits


def raw_labels(hits):
    return sorted({h[0] for h in hits})


KSH = 6
def shingles(norm):
    w = norm.split()
    if len(w) < KSH:
        return {" ".join(w)} if w else set()
    return {" ".join(w[i:i + KSH]) for i in range(len(w) - KSH + 1)}


def survives_intact(src_text, by_body, thresh=0.8):
    """True if src paragraph's shingles are >=thresh contained in ONE new
    paragraph -- i.e. it persisted (possibly reworded) rather than splitting."""
    ss = shingles(C.norm_soft(src_text))
    if not ss:
        return False
    for n in by_body:
        os_ = shingles(n)
        if os_ and len(ss & os_) / len(ss) >= thresh:
            return True
    return False


def main():
    os.chdir(REPO)
    rows = [l.split("\t") for l in open(EVENTS, encoding="utf-8").read().splitlines()]
    hdr = rows[0]
    events = [dict(zip(hdr, r)) for r in rows[1:]]

    # group by (path, sha_old, sha_new); cache parsed versions
    groups = defaultdict(list)
    for e in events:
        groups[(e["path"], e["sha_old"], e["sha_new"])].append(e)

    cache = {}
    def get_idx(sha, path):
        if (sha, path) not in cache:
            _, t = resolve(sha, path)
            cache[(sha, path)] = clause_index(t) if t else (defaultdict(list), {})
        return cache[(sha, path)]

    def labels_for_keys(by_key, keystr):
        """raw enumerator labels + whether any key is a pseudo-scope."""
        labs, pseudo = [], False
        for k in keystr.split("|"):
            scope, path = split_key(k)
            if scope:            # any non-empty scope came from *Term.* rule
                pseudo = True
            rec = by_key.get((scope, path))
            labs.append(rec[0] if rec else "?" + path)
        return labs, pseudo

    verdicts = []
    tally = Counter()
    for (path, s0, s1), evs in sorted(groups.items()):
        b0, k0map = get_idx(s0, path)
        b1, k1map = get_idx(s1, path)
        base = path.rsplit("/", 1)[-1]
        if SHOW:
            print("\n" + "#" * 78)
            print(f"# {base}  {s0[:10]} -> {s1[:10]}   ({len(evs)} candidate events)")
        for e in evs:
            kind = e["kind"]
            body = e["body"]
            verdict = "UNCERTAIN"
            reason = ""
            if kind == "RENUMBER":
                lab0 = raw_labels(find(b0, body))
                lab1 = raw_labels(find(b1, body))
                if lab0 and lab1 and set(lab0) != set(lab1):
                    verdict, reason = "CONFIRMED", f"label {lab0}->{lab1}"
                elif lab0 and lab1:
                    verdict, reason = "FALSE_POSITIVE", f"same literal label {lab0}; only recon path moved"
                else:
                    verdict, reason = "UNCERTAIN", f"body unmatched (lab0={lab0} lab1={lab1})"
                labstr = f"{'/'.join(lab0)} -> {'/'.join(lab1)}"
            elif kind == "SPLIT":
                # 1 old key -> >=2 new keys: check raw enumerators of those keys
                lab0, ps0 = labels_for_keys(k0map, e["old_keys"])
                lab1, ps1 = labels_for_keys(k1map, e["new_keys"])
                distinct1 = set(l for l in lab1 if not l.startswith("?"))
                # persistence: does the SOURCE paragraph survive intact in the new
                # version? if so it did not split (boilerplate-coexistence FP).
                oscope, opath = split_key(e["old_keys"].split("|")[0])
                orec = k0map.get((oscope, opath))
                survives = bool(orec) and survives_intact(orec[2], b1)
                if ps0 or ps1:
                    verdict, reason = "FALSE_POSITIVE", "*Term.*-scope reset (not a real enumerator split)"
                elif survives:
                    verdict, reason = "FALSE_POSITIVE", "source paragraph survives intact in new version (coexisting boilerplate)"
                elif len(distinct1) >= 2 and set(lab0) != distinct1:
                    verdict, reason = "CONFIRMED", f"1 label {lab0} -> {len(distinct1)} labels {sorted(distinct1)}, source not intact"
                else:
                    verdict, reason = "FALSE_POSITIVE", f"parts not distinct real labels {lab1}"
                labstr = f"{lab0} => {lab1}"
            elif kind == "MERGE":
                lab0, ps0 = labels_for_keys(k0map, e["old_keys"])
                lab1, ps1 = labels_for_keys(k1map, e["new_keys"])
                distinct0 = set(l for l in lab0 if not l.startswith("?"))
                nscope, npath = split_key(e["new_keys"].split("|")[0])
                nrec = k1map.get((nscope, npath))
                survives = bool(nrec) and survives_intact(nrec[2], b0)
                if ps0 or ps1:
                    verdict, reason = "FALSE_POSITIVE", "*Term.*-scope reset (not a real enumerator merge)"
                elif survives:
                    verdict, reason = "FALSE_POSITIVE", "target paragraph already existed intact in old version (coexisting boilerplate)"
                elif len(distinct0) >= 2 and distinct0 != set(lab1):
                    verdict, reason = "CONFIRMED", f"{len(distinct0)} labels {sorted(distinct0)} -> 1 label {lab1}, target not preexisting"
                else:
                    verdict, reason = "FALSE_POSITIVE", f"parts not distinct real labels {lab0}"
                labstr = f"{lab0} => {lab1}"
            tally[(kind, verdict)] += 1
            verdicts.append((kind, verdict, e["title"], base, s0[:10], s1[:10],
                             e["old_keys"], e["new_keys"], labstr, reason, body[:70]))
            if SHOW:
                print(f"  [{kind} {verdict}] {e['old_keys']} -> {e['new_keys']}")
                print(f"      raw: {labstr}   {reason}")
                print(f"      body: {body[:90]}")

    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("kind\tverdict\ttitle\tfile\tsha_old\tsha_new\told_keys\tnew_keys\t"
                 "raw_labels\treason\tbody\n")
        for v in verdicts:
            fh.write("\t".join(str(x) for x in v) + "\n")

    print("\n" + "=" * 74)
    print("VERIFICATION TALLY (raw-enumerator ground truth)")
    print("=" * 74)
    for kind in ("RENUMBER", "SPLIT", "MERGE"):
        tot = sum(v for (k, _), v in tally.items() if k == kind)
        conf = tally[(kind, "CONFIRMED")]
        fp = tally[(kind, "FALSE_POSITIVE")]
        unc = tally[(kind, "UNCERTAIN")]
        fpr = 100.0 * fp / tot if tot else 0
        print(f"  {kind:<9} candidates={tot:<4} CONFIRMED={conf:<4} "
              f"FALSE_POSITIVE={fp:<4} UNCERTAIN={unc:<3} FP-rate={fpr:.1f}%")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
