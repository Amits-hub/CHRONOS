# CHRONOS Phase 0 Data Spike — `spike/`

Read-only investigation of the eCFR Markdown corpus (`../corpus_ecfr/`, a
**blobless partial clone**) for the CHRONOS temporal-RAG project. Goal: learn how
the corpus is structured, how it changes over time, and what will break a naive
chunker — **before** any schema or pipeline is designed.

**Deliverable:** [`../docs/spike-findings.md`](../docs/spike-findings.md) — answers
to the nine spike questions (A1–A3, B4–B6, C7, D8, D9), before/after change
examples, the B5 statistics table, verified-vs-candidate change counts, open
questions, and chunking implications.

## Rules honoured
- The repo was **not modified**; git **history was read only**.
- Every statistic comes from a **re-runnable script**; the exact command is named
  next to each finding in the report.
- No numbers were estimated or guessed. Where a run failed or a sample was
  constrained (e.g. Title 01 has only 8 commits), the report says so.
- Ambiguous hierarchy results are reported under **both** parses (`*Term.*`
  scope-reset rule on and off).

## Tasks completed this session
1. **Prior-run audit.** `12_corpus.py` had produced empty output — it hangs on
   `git cat-file --batch` (unusable on this partial clone) and its D8 used an
   invalid git format string. Documented; replaced by `14_head_stats.py`.
2. **Clause-event verification.** Verified all 606 candidate clause events against
   raw enumerators: **64 renumbers / 2 splits / 0 merges confirmed** (the raw
   579/13/14 candidates are ~85–100 % false positive). `13_verify_events.py`.
3. **B5 at scale.** 122 sections (≥3 versions), 497 pairs. `08_versions.py`.
4. **B6** clause-length distribution, all 92 712 HEAD clauses. `14_head_stats.py`.
5. **D8** total chunk-versions from measured counts: 31 906 content-bearing
   file-versions → ~160 k–420 k chunk-versions. `14_head_stats.py`.
6. **D9** consolidated parsing hazards. `14_head_stats.py`.
7. Wrote `../docs/spike-findings.md`.

## Scripts

| Script | Question | What it does |
|---|---|---|
| `01_overview.sh` | mechanics | clone properties, real (message) dates, per-title commits |
| `02_structure.py` | A1/A2 | identifier representation, collisions, indentation (working tree) |
| `clauselib.py` | — | shared clause splitter (parse-with/without `*Term.*` reset) |
| `03_paths.py` | A2/A3 | reconstructed-path uniqueness & ambiguity |
| `04_deep.py` | A3 | diagnose over-deep reconstructions |
| `05_renames.sh` | B4 | rename census → `out/renames.tsv` |
| `06_renumber.py` | C7 | file/split-merge/clause renumber detectors |
| `07_example.sh` | C7 | print one before/after renumber |
| `08_versions.py` | B5/B6 | consecutive-version clause change buckets |
| `09_why_identical.py` | B5 | classify why identical pairs are identical |
| `10_clause_events.py` | C7 | emit clause-event **candidates** → `out/clause_events.tsv` |
| `11_verify_event.py` | C7 | raw-markdown dump of one event |
| `12_corpus.py` | B6/D8/D9 | **superseded** — `cat-file`-based, hangs on this clone |
| `13_verify_events.py` | C7 | **(new)** raw-enumerator verification of all candidates → `out/events_verified.tsv` |
| `14_head_stats.py` | B6/D8/D9 | **(new)** working-tree B6/D9 + `git log` D8 → `out/head_stats_full.txt` |

## Reproduce the headline numbers (from CHRONOS root)

```bash
bash spike/01_overview.sh
python spike/02_structure.py
bash spike/05_renames.sh
python spike/08_versions.py --per 50 --minver 3 --out spike/out/b5_scale
python spike/09_why_identical.py spike/out/b5_scale.tsv
python spike/13_verify_events.py
python spike/14_head_stats.py
```

Set `PYTHONIOENCODING=utf-8` for the Python scripts on Windows (the corpus
contains `§`, em-dashes and curly quotes).

## Key gotchas for anyone continuing
- **Dates:** parse `release: YYYY-MM-DD` from the commit **message**; git
  author/commit dates are a 2026 backfill artifact.
- **`git cat-file --batch` is unusably slow** on this blobless clone. For HEAD
  content, read the working tree (titles 1/17/34 are checked out). For history,
  `git log --name-status` (metadata) is fast; `git show <sha>:<path>` per blob is
  acceptable for small samples.
- **Constrain basename lookups to the intended title** — section numbers repeat
  across the 50 titles in history.
- **Nothing is indented.** Sub-clause hierarchy is reconstructed from bare
  `(a)/(1)/(i)` tokens and is a guess ~12 % of the time; `(i)/(v)/(x)` are
  roman/alpha-ambiguous; definitions reset scope only on an italic `*Term.*`.
