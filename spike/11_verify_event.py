#!/usr/bin/env python3
"""spike/11_verify_event.py -- show the RAW markdown behind one detected event,
so a claimed RENUMBER/SPLIT/MERGE can be confirmed or thrown out by eye.

Usage (from CHRONOS root):
  python spike/11_verify_event.py <path> <sha_old> <sha_new> <grep-substring>
Prints the matching paragraphs, as written, from both versions.
"""
import os, re, sys, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clauselib as C

REPO = os.environ.get("REPO", "corpus_ecfr")


def git(*a):
    r = subprocess.run(["git"] + list(a), capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def resolve(sha, path):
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


def dump(label, sha, path, needle):
    p, t = resolve(sha, path)
    print("=" * 76)
    print(f"{label}  sha={sha[:10]}  release={git('log','-1','--format=%s',sha).strip()}")
    print(f"  path at this commit: {p}")
    if not t:
        print("  <<could not read>>"); return
    meta, cl = C.parse_section(t, defs_scope=True)
    n = needle.lower()
    hit = False
    for c in cl:
        if n in C.norm_soft(c["text"]):
            hit = True
            print(f"  line {c['line']+1:<4} kind={c['kind']:<8} raw={c['raw_tok']:<12} "
                  f"scope={c.get('scope','')[:20]:<20} path={c['path']}"
                  f"{'  <AMBIG>' if c['ambiguous'] else ''}")
            print(f"      {c['text'][:300]}")
    if not hit:
        print("  (no paragraph matched that substring)")


if __name__ == "__main__":
    path, s0, s1, needle = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    os.chdir(REPO)
    dump("BEFORE", s0, path, needle)
    dump("AFTER ", s1, path, needle)
