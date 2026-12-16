#!/usr/bin/env python3
"""spike/03_paths.py -- A2/A3: are reconstructed clause paths unique keys?

Runs the clauselib parser over every section at HEAD in titles 1/17/34 and
reports: path uniqueness, ambiguity rate, clause counts, chunk-unit shape.

Usage (from CHRONOS root):
  python spike/03_paths.py
  python spike/03_paths.py --show 34        # dump worked examples for a title
"""
import os, sys, re
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clauselib as C

REPO = os.environ.get("REPO", "corpus_ecfr")
TITLES = {
    "01": "ecfr/title-01-General-Provisions",
    "17": "ecfr/title-17-Commodity-Securities-Exchanges",
    "34": "ecfr/title-34-Education",
}

def md_files(root):
    for dp, _, fns in os.walk(root):
        for fn in sorted(fns):
            if fn.endswith(".md"):
                yield os.path.join(dp, fn).replace("\\", "/")

def analyse(root, defs_scope):
    st = dict(nfiles=0, nclauses=0, ncite=0, npre=0, ndef=0, namb=0,
              dup_files=0, empty_files=0, files_amb=0)
    depth_hist = Counter(); dup_detail = Counter(); dup_examples = []
    cpf = []
    for path in md_files(root):
        raw = open(path, "rb").read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            print("UNDECODABLE", path); continue
        meta, cl = C.parse_section(text, defs_scope=defs_scope)
        st["nfiles"] += 1
        cl_only = [c for c in cl if c["kind"] == "clause" and c["raw_tok"]]
        st["nclauses"] += len(cl_only)
        st["ncite"] += sum(1 for c in cl if c["kind"] == "citation")
        st["npre"] += sum(1 for c in cl if c["kind"] == "preamble")
        st["ndef"] += sum(1 for c in cl if c["kind"] == "defterm")
        if not [c for c in cl if c["kind"] in ("clause", "preamble", "defterm")]:
            st["empty_files"] += 1
        amb_here = sum(1 for c in cl_only if c["ambiguous"])
        st["namb"] += amb_here
        if amb_here:
            st["files_amb"] += 1
        cpf.append(len(cl_only))
        for c in cl_only:
            depth_hist[c["path"].count(".") + 1] += 1
        # uniqueness key = (definition scope, reconstructed path)
        pc = Counter((c.get("scope", ""), c["path"]) for c in cl_only)
        dups = {k: v for k, v in pc.items() if v > 1}
        if dups:
            st["dup_files"] += 1
            for k, v in dups.items():
                dup_detail[v] += 1
            if len(dup_examples) < 8:
                dup_examples.append((path, {(s[:18] + "|" + p): v
                                            for (s, p), v in list(dups.items())[:5]}))
    st["depth_hist"] = depth_hist; st["dup_detail"] = dup_detail
    st["dup_examples"] = dup_examples; st["cpf"] = cpf
    return st


def show_stats(label, st):
    cpf = st["cpf"]
    print(f"  --- {label} ---")
    print(f"    enumerated clauses                : {st['nclauses']}")
    print(f"    unenumerated preamble paragraphs   : {st['npre']}")
    print(f"    italicised definition terms        : {st['ndef']}")
    print(f"    citation/source footers            : {st['ncite']}")
    print(f"    clauses/file min={min(cpf)} median={sorted(cpf)[len(cpf)//2]} max={max(cpf)}")
    dh = st["depth_hist"]
    print(f"    max reconstructed depth            : {max(dh) if dh else 0}")
    print(f"    depth histogram                    : "
          f"{dict(sorted((k,v) for k,v in dh.items() if k<=8))}"
          f"{'  +deeper:'+str(sum(v for k,v in dh.items() if k>8)) if any(k>8 for k in dh) else ''}")
    print(f"    AMBIGUOUS placements               : {st['namb']} "
          f"({100.0*st['namb']/max(st['nclauses'],1):.2f}% of clauses, {st['files_amb']} files)")
    print(f"    files with a REPEATED (scope,path) : {st['dup_files']} "
          f"({100.0*st['dup_files']/max(st['nfiles'],1):.2f}%)")
    print(f"    repeat multiplicity                : {dict(sorted(st['dup_detail'].items()))}")
    for p, d in st["dup_examples"][:3]:
        print(f"       {d} <- {p}")


def main():
    os.chdir(REPO)
    show = None
    if "--show" in sys.argv:
        show = sys.argv[sys.argv.index("--show") + 1]

    for tnum, root in TITLES.items():
        if show and tnum != show:
            continue
        print("=" * 78)
        naive = analyse(root, defs_scope=False)
        print(f"TITLE {tnum}   section files={naive['nfiles']}  "
              f"files with no body text={naive['empty_files']}")
        show_stats("NAIVE state machine (no definition-scope reset)", naive)
        scoped = analyse(root, defs_scope=True)
        show_stats("WITH definition-scope reset at '*Term.*' paragraphs", scoped)

    if show:
        print("\n" + "#" * 78)
        print("# WORKED EXAMPLE: reconstructed paths for one real file")
        print("#" * 78)
        target = None
        for path in md_files(TITLES[show]):
            raw = open(path, "rb").read().decode("utf-8", "replace")
            meta, cl = C.parse_section(raw, defs_scope=True)
            if sum(1 for c in cl if c["kind"] == "clause" and c["raw_tok"]) >= 12:
                target = (path, meta, cl); break
        if target:
            path, meta, cl = target
            print(f"FILE: {path}")
            print(f"HEADING: {meta['heading']}")
            for c in cl:
                if c["kind"] == "citation":
                    print(f"  [cite]                 {c['text'][:60]}")
                    continue
                flag = " <AMBIG>" if c["ambiguous"] else ""
                print(f"  path={c['path']:<14} raw={c['raw_tok']:<10}{flag} :: {c['text'][:70]}")

if __name__ == "__main__":
    main()
