# CHRONOS Phase 0 Data Spike — Findings

**Corpus:** eCFR Markdown mirror (`corpus_ecfr/`), a **blobless partial clone**
(`blob:none`, promisor remote, *not* shallow). Analysis restricted to the three
sparse-checked-out titles: **01 General Provisions**, **17 Commodity & Securities
Exchanges**, **34 Education**.

**Date of run:** 2026-09-03. All statistics below come from re-runnable scripts in
`spike/`; the exact command is named under each finding. Nothing in the repo was
modified; history was read only.

**A note on method.** The previous spike's `spike/12_corpus.py` reads every HEAD
blob through `git cat-file --batch`. On this blobless partial clone that path is
pathologically slow (it did not finish title 01 in 120 s), and its D8 block also
used an invalid `git --format=@` (this git build rejects bare literal formats —
`fatal: invalid --pretty format`). It never produced output. B6/D8/D9 were
therefore re-implemented in **`spike/14_head_stats.py`**, which reads the
**working tree** for HEAD content (the sparse checkout has every HEAD file on
disk — the same approach `02_structure.py` uses, and it reads all 7 050 files in
seconds) and uses `git log --name-status` (commit metadata only, no blob reads)
for D8. Results are identical in kind to what `12_corpus.py` intended.

---

## 0. Status of prior runs (Task 1)

| Artifact | Status |
|---|---|
| `spike/out/b5_pilot.tsv`, `.sections.tsv` | present (prior pilot, 262 pairs) |
| `spike/out/renames.tsv` | present (1 336 rename records) |
| `spike/out/clause_events.tsv` | present (606 clause-event **candidates**) |
| `spike/out/splitmerge.txt/.err` | present (cross-file split/merge scan: 0 found) |
| `spike/out/corpus_b6_d9.txt` | **empty** — `12_corpus.py` never completed (see method note) |
| `spike/out/corpus_sizes.tsv`, `corpus_clausecounts.tsv` | **never written** |

Re-runs completed this session:
`spike/out/b5_scale.tsv` (B5 at scale), `spike/out/head_b6_d9.txt` +
`spike/out/head_stats_full.txt` (B6/D8/D9), `spike/out/events_verified.tsv`
(clause-event verification), `spike/out/structure.txt` (A1–A3).

---

## Corpus & git mechanics (confirmed)

`bash spike/01_overview.sh`

- Clone: `partialclonefilter=blob:none`, `promisor=true`, shallow=**no**, 2 368 commits.
- **Git author/commit dates are a backfill artifact** — every commit's author date is
  2026-04-06/07. The real version timestamps live in the commit **subject**
  (`release: YYYY-MM-DD`), spanning **2012-09-30 → 2025-12-31** (2 367 distinct). Any
  temporal logic must parse the message, never the git date.
- All **50** CFR titles appear across history (49 in the HEAD tree); the sparse
  checkout limits only the working tree, not history.
- Per-title reach:

  | Title | Commits | First release | Last release | Files at HEAD |
  |---|--:|---|---|--:|
  | 01 | 8 | 2015-12-18 | 2022-12-29 | 288 |
  | 17 | 398 | 2016-12-31 | 2025-12-31 | 3 519 |
  | 34 | 124 | 2016-12-19 | 2025-10-31 | 3 243 |

  **Title 01 has only 8 commits** — this caps version depth for every title-01
  section and is called out wherever it constrains a sample.
- File paths are **not stable**: `git log --follow --name-only` is the verified way
  to recover a file's path at each commit. Any script that resolves a section by
  basename **must constrain the path to the intended title** — section numbers
  repeat across the 50 titles (a prior diagnostic matched a Title-30 file when
  looking for Title-34).

---

## A1 — How are clause identifiers represented?

`python spike/02_structure.py` (→ `spike/out/structure.txt`)

- Every section is a single Markdown file whose **only** heading is a level-5
  ATX heading: `##### § <num> <title>`. Heading-level histogram is `{5: N}` for
  all three titles — no nesting is expressed through heading depth.
- Sub-clause enumerators are **inline prose at line start**: `(a) `, `(1) `,
  `(i) `, `(A) `. They are never bold/italic-wrapped as structure (bold-lead
  lines = 0 in all titles) and never numbered by Markdown list syntax.
- **There is zero indentation anywhere** (`INDENTED enumerator lines = 0` in all
  three titles). Hierarchy is entirely flat and must be reconstructed from the
  bare token sequence using the eCFR alphabet cycle
  (lower-alpha → digit → lower-roman → UPPER-alpha → …).
- Enumerator token-kind counts (HEAD): e.g. Title 17 has 14 538 digit, 11 838
  lower-roman, 10 094 lower-alpha, 5 080 upper-alpha tokens — roman markers are
  extremely common, which drives the `(i)/(v)/(x)` ambiguity below.

## A2 — Do identifiers collide / repeat within a file?

- **Section-heading collisions:** Title 34 has **3 246 headings across 3 243
  files** — 3 files carry more than one `##### §` heading (confirmed genuine
  same-identifier collisions). Titles 01 and 17 are exactly one heading per file.
  Title 34 also contains **range files** (e.g. `section-105.12-105.19.md`), so
  "one file = one section number" is false.
- **Bare-token collisions:** a leading enumerator token repeats within the same
  file in **11.5 %** of Title-01 files, **33.0 %** of Title-17 files, and
  **34.7 %** of Title-34 files. A bare `(2)` is therefore not a unique key inside
  a section; only the *reconstructed path* (e.g. `a.1.ii`) can be, and that
  reconstruction is a guess wherever tokens are ambiguous.
- **`(i)/(v)/(x)` ambiguity:** these are valid both as lower-alpha letters and as
  roman numerals. The parser flags each placement it had to guess; ambiguous
  placements are **4.8 %** (Title 01), **12.8 %** (Title 17), **12.1 %**
  (Title 34) of all reconstructed clauses (`spike/14_head_stats.py`).

## A3 — What is the natural chunk unit, and what does the missing-marker cost?

- The natural unit is the **enumerated clause** (a `(x)` paragraph), nested under
  its section. Clauses-per-file at HEAD (`spike/14_head_stats.py`,
  `defs_scope=ON`): median 3 / mean 5.5 (Title 01), median 5 / mean 14.9
  (Title 17), median 6 / mean 11.9 (Title 34).
- In **definitions** sections the enumeration scope resets are carried only by an
  italic `*Term.*` paragraph — a **semantic**, not structural, marker.
  `clauselib.py` can parse with (`defs_scope=True`) or without (`False`) this
  rule. **Both parses are reported everywhere below.** The cost of not modelling
  it shows up as absurd nesting depth:

  | Title | Max reconstructed depth, `defs_scope=ON` | `defs_scope=OFF` |
  |---|--:|--:|
  | 01 | 4 | 4 |
  | 17 | **8** | **28** |
  | 34 | **9** | **18** |

  The depth-28 Title-17 result is entirely an over-nesting artifact of the
  missing `*Term.*` reset (traced to `section-1.3.md`, the 128 KB definitions
  file). Clause **text lengths** are identical under both parses (only the path
  depth changes), so B6 below is parse-independent.

---

## B4 — Are file paths stable across versions? (renames)

`bash spike/05_renames.sh` (→ `spike/out/renames.tsv`)

- **1 336 rename records across 42 commits.** Of these, **1 230 are R100 pure
  renames** — the file moved with **zero content change**. These are almost all
  *directory-heading* edits (the directory name encodes the part/subpart heading)
  or `subjectgroup-ECFR<hash>` regroupings. Example (Title 34, commit
  `56a0f64c`, 2025-08-15): `.../part-656-…-Foreign-Language-Area-Studies-Foreign-Language-International-Studies/…/section-656.1.md`
  → `.../part-656-…-Foreign-Language-Area-Studies/…/section-656.1.md` — same
  section, renamed parent directory.
- A naive path-keyed store would read every one of these 1 230 as a
  delete + re-add.
- **Section-number changes** (a real file-level renumber, case-insensitive):
  **51 records across 10 commits**. Prior manual verification confirmed **48
  genuine renumbers across 7 commits**; the extra records are git
  rename-detection artifacts inside large same-commit reshuffles (e.g. the
  Title-34 part-200 block shifting `200.5x → 200.6x`, which git pairs
  ambiguously in both directions). See the worked example in C7.

---

## B5 — Clause-level change between consecutive versions

`python spike/08_versions.py --per 50 --minver 3 --out spike/out/b5_scale`

**Sample:** 122 sections with ≥3 versions each — **28** (Title 01, the maximum
its 8 commits allow), **50** (Title 17), **44** (Title 34) — giving **497
consecutive version pairs** and **10 181 aligned clause keys**. Sections chosen by
a deterministic stride so the sample spreads across parts.

Alignment key = (definition scope, reconstructed dotted path). Buckets over the
union of keys per pair:

| Bucket (requested name) | Count | % of keys |
|---|--:|--:|
| **byte-identical** | 9 066 | **89.05 %** |
| **whitespace / casing / punctuation-only** (cosmetic) | 44 | **0.43 %** |
| **same identifier, changed text** (reworded) | 304 | **2.99 %** |
| **added** | 506 | **4.97 %** |
| **removed** | 261 | **2.56 %** |

Per title:

| Title | Pairs | Keys | identical | cosmetic | reworded | added | removed |
|---|--:|--:|--:|--:|--:|--:|--:|
| 01 | 65 | 684 | 75.73 % | 0.73 % | 10.38 % | 7.60 % | 5.56 % |
| 17 | 304 | 7 364 | 93.36 % | 0.10 % | 1.28 % | 3.08 % | 2.19 % |
| 34 | 128 | 2 133 | 78.43 % | 1.50 % | 6.52 % | 10.64 % | 2.91 % |

**384 of 497 pairs (77 %) are 100 % identical at clause level.**
`python spike/09_why_identical.py spike/out/b5_scale.tsv` classifies why, with
**zero residual "real body change my clause map missed"**:

| Cause of an "identical" pair | Count | % |
|---|--:|--:|
| trailing-whitespace / blank-line churn only | 339 | 88.3 % |
| editorial "Link to an amendment published at…" note only | 25 | 6.5 % |
| blob byte-identical (rename-only commit) | 15 | 3.9 % |
| one side unreadable via basename (rename) | 5 | 1.3 % |

Worked example of the dominant churn (`section-12.1.md`, `5f95d413 → 5e8c7335`):
`(b) Requests for subscriptions to the Federal Register may be made as follows:`
gained a single trailing space and nothing else. **Editorial-note churn**
(the "Link to an amendment" paragraph appearing/disappearing) affected 16 / 21 /
35 pairs in titles 01 / 17 / 34.

---

## B6 — Clause length distribution (tokens)

`python spike/14_head_stats.py` — **all 92 712 clauses at HEAD** (working tree),
whitespace token count (stated as such — a crude proxy, not a real tokenizer).
Length is identical under `defs_scope` ON and OFF.

| Title | n clauses | min | median | p95 | max | mean |
|---|--:|--:|--:|--:|--:|--:|
| 01 | 1 596 | 1 | 29 | 108 | 255 | 39.4 |
| 17 | 52 563 | 1 | 30 | 115 | 935 | 41.2 |
| 34 | 38 553 | 1 | 22 | 73 | 657 | 28.5 |
| **ALL** | **92 712** | 1 | **26** | **99** | **935** | 35.9 |

Clause length is short and right-skewed: half of all clauses are ≤26 tokens, but
a thin tail reaches ~900. (Cross-check: the B5 stride sample gives median 32 / 32
/ 26 per title — consistent.)

---

## C7 — Renumber / split / merge change events

### File-level (verified above in B4): 48 genuine renumbers / 7 commits.

**Before/after example — full file renumber with body cross-reference update.**
`bash spike/07_example.sh 1ed71eca... <old> <new>` — Title 01, commit
`1ed71eca` (release 2017-10-20):

```
OLD  ecfr/title-01-…/chapter-IV-Miscellaneous-Agencies/part-456-…-Freedom-Information-Act/section-456.1.md
NEW  ecfr/title-01-…/chapter-VI-National-Capital-Planning-Commission/part-602-…-Regulations/section-602.1.md

- ##### § 456.1 General information.
+ ##### § 602.1 Purpose.
- … processed under this part and in accordance with part 455 of Title 1 …
+ … processed under this part and in accordance with part 603 of Title 1 …
```

The section number, the heading title, the chapter/part path **and an internal
cross-reference** (`part 455 → part 603`) all move together in one commit.

### Clause-level: candidates vs. verified

The prior `spike/10_clause_events.py` emitted **579 RENUMBER, 13 SPLIT, 14 MERGE
candidates** into `spike/out/clause_events.tsv`. **These are unverified** — they
are matched on the *reconstructed* dotted path, which is a guess wherever the
hierarchy is ambiguous. **`spike/13_verify_events.py`** re-reads both blobs for
**all 17 distinct (file, commit-pair) groups (12 files)** and re-derives each
event from the **literal enumerator tokens** a human sees in the source
(`git cat-file`-free, via `git show`). Verdict rules: a RENUMBER is confirmed
only if the literal label actually changed; a SPLIT/MERGE only if the parts carry
distinct real enumerators, none of the keys is a spurious `*Term.*` pseudo-scope,
and the source paragraph does **not** survive intact (shingle-containment ≥ 0.8)
in the other version.

`python spike/13_verify_events.py` → `spike/out/events_verified.tsv`:

| Event | Candidates | **Confirmed** | False positive | FP-rate |
|---|--:|--:|--:|--:|
| RENUMBER | 579 | **64** | 515 | 88.9 % |
| SPLIT | 13 | **2** | 11 | 84.6 % |
| MERGE | 14 | **0** | 14 | 100 % |

**Do not cite 579 / 13 / 14 as findings.** The verified counts are **64
renumbers, 2 splits, 0 merges** within the sampled files.

Where the false positives come from (both are the ambiguous-hierarchy hazards):
- **`*Term.*` scope resets** — every FP split/merge is in `section-1.3.md`
  (the CFTC definitions file). Garbage "scopes" like `Where: P`, `Provided
  further,`, `Major swap participant` come from `DEFTERM_RE` firing on italic
  formula intros, not real definition terms. (Confirmed false-positive case from
  the prior spike.)
- **`(v)`-as-roman + coexisting boilerplate** — e.g. `section-1.17.md`
  `(viii)`/`(ix)` reconstructed as `v.viii`/`v.ix` in one version and
  `c.5.viii`/`c.5.ix` in the next; both paragraphs exist in both versions
  (only "Director of the Division…" was renamed), so nothing split.

**The 64 confirmed renumbers are dominated by definition relettering** (55 of 64
in `section-1.3.md`), e.g. `(a) Board of trade → (c)`, `(b) Business day → (e)`,
`(c) Clearing member → (k)` — a new alphabetical term is inserted and every later
term reletters. The rest are FOIA-procedure renumbers, e.g. `section-12.1.md`
`(b)→(d)`, `(c)→(e)`; `section-304.3.md` `(c)→(d)`.

**Before/after example — genuine clause SPLIT (confirmed).**
`section-304.3.md`, commits `49e15c → 8186d9`:

```
BEFORE (b) *Description of records sought.* You must describe the records that you seek …
AFTER  (b) *Description of records sought.* (1) You must describe the records that you seek …
                                            ^^^  new sub-clause (1), then a (2) later
```
The single `(b)` paragraph became `(b)(1)`, `(b)(2)`. Note the `(1)` sits
**mid-line, after the italic caption** — invisible to a `^`-anchored enumerator
parser (see D9).

**Before/after example — genuine clause SPLIT (confirmed).**
`section-304.6.md`, commits `49e15c → 8186d9`: the `(b) *Grants of requests.*`
paragraph kept its intro but its trailing "markings" sentences were lifted into a
brand-new `(d) *Markings on released documents.*`:

```
BEFORE (b) *Grants of requests.* Ordinarily … Records disclosed in part will be marked
       or annotated to show the amount of information deleted … The location of the
       information deleted also will be indicated on the record, if technically feasible.
AFTER  (b) *Grants of requests.* Ordinarily … the availability of its FOIA Public Liaison …
       (d) *Markings on released documents.* Records disclosed in part will be marked or
       annotated to show the amount of information deleted … if technically feasible.
```

---

## D8 — Total chunk-versions if titles 1, 17, 34 were fully ingested

`python spike/14_head_stats.py` — D8 block, from `git log --name-status -M`
(commit metadata, exact) × measured clauses-per-file.

**Content-bearing file-versions** (Added + Modified + rename-with-content-change;
excludes R100 pure renames and deletes):

| Title | A | M | R100 (pure) | R<100 (+content) | D | **Content-bearing versions** |
|---|--:|--:|--:|--:|--:|--:|
| 01 | 311 | 235 | 0 | 9 | 23 | **555** |
| 17 | 3 630 | 19 003 | 969 | 16 | 111 | **22 649** |
| 34 | 4 048 | 4 573 | 261 | 81 | 805 | **8 702** |
| **ALL** | | | **1 230** | | | **31 906** |

Clauses-per-file at HEAD (measured, same run): **mean 13.15, median 5.**

**Total chunk-versions = 31 906 × (clauses per file):**
- mean product: **31 906 × 13.15 ≈ 419 600 chunk-versions**
- median product: **31 906 × 5 ≈ 159 500 chunk-versions**

Both numbers are the **product of two directly measured quantities**, not an
extrapolation from a sample. **Caveat:** the clause-per-file multiplier is
measured at **HEAD only**; historical versions had somewhat fewer clauses (the
corpus grows over time), so this is an upper-leaning estimate of the true total.
Computing the exact per-version clause count would require parsing all 31 906
historical blobs — feasible but not attempted here because `git cat-file` on this
partial clone is prohibitively slow (see method note). B5 shows clause sets are
~89 % stable version-to-version, so the multiplier is a reasonable central value.

If pure renames (1 230) are also counted as new path-versions, add them to the
file-version base; they carry no new clause *content* but do create new *paths*.

---

## D9 — Parsing hazards (consolidated)

`python spike/14_head_stats.py` — census over all 7 050 HEAD files.

**Encoding (good news):** 100 % strict-UTF-8-decodable, **no BOM anywhere**.
Two consistency issues: **100 % of files have no trailing newline**, and
**95.1 % contain CRLF** line endings. 19 distinct non-ASCII codepoints, all
expected: `§` (24 928), em-dash (6 462), curly quotes, and a handful of math
signs (`× − ± ≤ ÷ °`, one `□`, one `€`).

**Structural hazards (files affected / 7 050):**

| Hazard | Files | % | Why it breaks naive parsing |
|---|--:|--:|---|
| escaped-bracket citation footer `\[…\]` | 2 554 | 36.2 % | a non-clause paragraph that must be excluded from clause text |
| `(Authority: …)` / Cross-Reference paragraph | 1 799 | 25.5 % | trailing non-clause prose that isn't a `(x)` clause |
| mid-line sub-enumerator after italic caption | 994 | 14.1 % | `(1)` after `*Term.*` on the same line is invisible to a `^`-anchored parser — **hides real sub-clauses and splits** (see 304.3) |
| `[Reserved]` section headings | 347 (17+209+121 by title) | — | a section with no body |
| genuine `§§` range headings | 158 | 2.2 % | one file spans several section numbers |
| contains a Markdown table | 93 | 1.3 % | pipe rows are not clauses |
| references an image / figure | 23 | 0.3 % | non-text content the store can't chunk as prose |
| filename contains a space | 15 | 0.2 % | breaks whitespace-split path handling |
| **> 1 section heading in one file** | **3** | 0.04 % | the Title-34 genuine collisions — one file, several sections |

(The script's loose "heading looks like a RANGE" regex over-reports at 18.9 %
because it also matches the words "to"/hyphens in heading titles; the **158**
figure above is the exact `§§`/`to`-range count from `02_structure.py`.)

Plus the two ambiguity hazards already quantified in A2/A3:
- **flat hierarchy** (zero indentation) → path must be reconstructed; 12–13 % of
  Title-17/34 clause placements are guesses.
- **`(i)/(v)/(x)` roman/alpha ambiguity** and **`*Term.*`-only scope resets** →
  the direct cause of the 84–100 % false-positive rate on clause split/merge
  detection, and of the depth-28 over-nesting.

---

## Open questions

1. **Exact historical chunk count.** D8's multiplier is HEAD-only. An exact total
   needs per-version clause counts, which needs a fast historical-blob reader —
   `git cat-file --batch` is unusably slow on this blobless clone. Is a full
   (non-partial) reclone, or a one-time `git repack`/blob prefetch, acceptable
   for ingestion?
2. **Robust clause-split/merge detection.** The current shingle+path detector is
   ~85–100 % false positive at clause level. A reliable detector likely needs the
   literal-enumerator + paragraph-persistence checks from
   `13_verify_events.py` built in, not bolted on after.
3. **`*Term.*` scope modelling.** Definitions sections need the italic-term reset
   to parse at all (depth 28 → 8 without it). But `*Term.*` also matches formula
   intros (`*Where:*`, `*Provided further,*`). What is the precise rule that
   separates a definition term from an emphasised prose lead-in?
4. **Range files** (`section-105.12-105.19.md`, 158 files) and **multi-heading
   files** (3 in Title 34) violate one-section-per-file. How should a chunk key
   address a clause inside a range file?
5. **Cross-title scope.** Only 3 of 50 titles were analysed. Titles 17/34 already
   differ (33 % vs 35 % token collision; different renumber behaviour). The other
   47 titles are unmeasured.
6. **`git log --follow` reliability** across the R100 directory-rename churn — it
   worked on every sampled section, but 1 230 pure renames is a lot of surface for
   follow to lose a file.

---

## What this implies for chunking strategy (factual)

- **The chunk unit should be the enumerated clause under its section**, keyed by
  (title, section number, reconstructed dotted path, definition scope) — *not* by
  file path. File paths churn heavily (1 230 pure renames) and are not stable
  keys.
- **The dotted-path key is only as trustworthy as the reconstruction.** 12–13 %
  of Title-17/34 placements are guesses; the store must record a confidence /
  ambiguity flag per clause and must model the `*Term.*` scope reset, or
  definition sections will over-nest and mis-key.
- **Change detection must run on normalized text, not raw bytes.** 77 % of version
  pairs are byte-different but clause-identical; the differences are trailing
  whitespace (88 %), editorial notes (6 %), and rename-only commits (4 %). A
  bitemporal store that invalidates on raw diff would re-embed ~4× more chunks
  than have actually changed. Normalizing whitespace + stripping the "Link to an
  amendment" note + treating R100 renames as identity captures essentially all of
  it (zero residual real changes were missed in the B5 sample).
- **File-level renumbers cascade into body text** (part 455 → 603 example), so
  invalidation of a renumbered section must also re-check cross-references that
  point at it.
- **Version volume is large but change is sparse.** ~32 k content-bearing
  file-versions → a few-hundred-thousand chunk-versions across just 3 titles, yet
  only ~10 % of clause keys change between consecutive versions. Bitemporal
  storage should exploit that sparsity (store deltas / dedupe identical clause
  versions) rather than materialize every clause at every release.
- **Split/merge is rare and hard.** Only 2 genuine clause splits and 0 merges
  were confirmed in the sampled files; the automated detector is dominated by
  false positives. Treat clause split/merge as a **low-frequency, high-review**
  event class, not something to trust from the current heuristic unattended.

---

### Script index (all re-runnable from CHRONOS root)

| Script | Produces |
|---|---|
| `bash spike/01_overview.sh` | clone/commit/date/title facts |
| `python spike/02_structure.py` | A1/A2 structure (`out/structure.txt`) |
| `bash spike/05_renames.sh` | B4 rename census (`out/renames.tsv`) |
| `bash spike/07_example.sh <sha> <old> <new>` | one before/after renumber |
| `python spike/08_versions.py --per 50 --minver 3 --out spike/out/b5_scale` | B5 (`out/b5_scale.tsv`) |
| `python spike/09_why_identical.py spike/out/b5_scale.tsv` | why pairs are identical |
| `python spike/13_verify_events.py` | C7 verification (`out/events_verified.tsv`) |
| `python spike/14_head_stats.py` | B6/D8/D9 (`out/head_stats_full.txt`, `out/head_clausecounts.tsv`) |
| `python spike/11_verify_event.py <path> <sha0> <sha1> <needle>` | raw dump of one event |

*New this session:* `spike/13_verify_events.py`, `spike/14_head_stats.py`.
