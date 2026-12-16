# CHRONOS

**Change History Retrieval Over Non-static Organizational Sources**

A bitemporal retrieval engine for versioned legal documents that eliminates
temporal leakage — the class of retrieval-augmented-generation (RAG) failures
where a system answers a question about the past using a document version that
did not yet exist at that time.

---

## Table of Contents

1. [The Problem](#the-problem)
2. [What CHRONOS Does](#what-chronos-does)
3. [How CHRONOS Is Different](#how-chronos-is-different)
4. [Key Concepts](#key-concepts)
5. [Architecture](#architecture)
6. [Data Model](#data-model)
7. [Backend](#backend)
8. [Frontend](#frontend)
9. [The LLM Layer](#the-llm-layer)
10. [End-to-End Workflows](#end-to-end-workflows)
11. [Project Layout](#project-layout)
12. [Setup](#setup)
13. [Running the Demo](#running-the-demo)
14. [Testing](#testing)
15. [Evaluation and Results](#evaluation-and-results)
16. [Scope and Limitations](#scope-and-limitations)
17. [Future Work](#future-work)
18. [Citation](#citation)

---

## The Problem

Legal and regulatory documents change over time. When a citizen asks a question
about a rule that was in force on a specific date, the answer depends not only
on the text of the rule but on *which version* of the rule was legally
effective on that date. The Electronic Code of Federal Regulations (eCFR)
captures this history in a public git repository, with one commit per release.

Standard retrieval-augmented generation (RAG) systems ignore this dimension.
They rank over the current corpus, retrieve the most lexically or semantically
similar passage, and pass it to a language model. When the query refers to a
historical moment, the retrieved passage is often the *modern* version of the
clause — one that may not have existed when the user's question was meaningful.

This failure mode is called **temporal leakage**. It produces fluent, confident,
and cited answers that are legally wrong. It is not a hallucination in the
classical sense: the citation is a real clause. Only its temporal context is
wrong. This makes it harder to catch with standard verification techniques.

Recent evaluations of commercial legal research tools found hallucination
rates between 17% and 33%, contradicting vendor claims of hallucination-free
operation. A substantial subset of those failures are temporal.

---

## What CHRONOS Does

CHRONOS treats temporal validity as a **first-class property of the document
store**, not as a post-retrieval filter and not as a soft ranking signal.

Every clause version is stored with an explicit validity interval
`[valid_from, valid_to)`. The interval is derived from the release commit that
introduced the clause — the commit subject `release: YYYY-MM-DD` is the only
source of truth for the effective date.

Retrieval applies the half-open predicate

```
valid_from <= as_of < valid_to
```

as a **database filter that runs before ranking**. Because the filter is a
`WHERE` clause, no ranking function — keyword, vector, or hybrid — can pull a
clause outside the requested time window into the result set. The guarantee is
structural, not statistical.

The system also provides:

- **Clause-level lineage** — how each clause changed across releases,
  classified into eight transition types (add, delete, substantive edit,
  cosmetic edit, renumber, split, merge, exact).
- **Point-in-time section snapshots** — what any section looked like on any
  date.
- **A grounded answer layer** — an LLM that produces a JSON answer with
  verified citations, in one of two modes: `chronos` (bitemporal pre-filter)
  or `unfiltered_prompted` (same prompt template, no temporal filter).
- **An empirical benchmark** — CHRONOS vs three non-temporal baselines over
  historical eCFR test cases.

---

## How CHRONOS Is Different

Most RAG systems assume a static corpus. Temporal retrieval is a well-studied
problem in the information-retrieval literature, but the standard approaches
fall into three categories that CHRONOS deliberately departs from:

| Approach | How it works | Limitation |
|---|---|---|
| **Standard RAG** | Rank over current corpus, no temporal awareness | Retrieves wrong-era clauses for historical queries |
| **Post-filter** | Rank over full corpus, then discard out-of-window hits | Loses recall — the top-k shrinks after filtering |
| **Soft re-rank** (TempRALM-style) | Blend similarity with a temporal proximity score | A strong semantic match can override the temporal signal |
| **CHRONOS** | Apply the validity predicate as a pre-filter in SQL | No leakage, no recall loss, no ranking override |

The distinguishing property is **filter-before-rank**. Post-filtering and soft
re-ranking both allow out-of-window clauses into the candidate set; CHRONOS
does not. This is why CHRONOS reaches 0.00% temporal leakage without losing
Hit@5, while post-filter reaches the same leakage figure at the cost of recall
and soft re-rank never guarantees zero leakage at all.

A second differentiator is the **grounded answer layer**. The LLM operates in
JSON mode with a frozen prompt template, verifies every citation against the
retrieved clause keys before returning the answer, and abstains with the
literal string `insufficient evidence` rather than fabricate. Fabricated
citations are silently dropped and recorded as verification failures in the
response metadata.

---

## Key Concepts

**Bitemporal data.** A data model where every row carries two time dimensions.
CHRONOS uses one: **valid time** — the period during which a clause was legally
in force. The second dimension, transaction time (when the row was written to
the database), is stored but not used for retrieval.

**Half-open validity window.** The interval `[valid_from, valid_to)` includes
`valid_from` but excludes `valid_to`. This is the standard temporal-database
convention, and it prevents double-counting at transition boundaries: when a
clause is superseded on 2022-05-04, the old version closes at 2022-05-04 and
the new version opens at 2022-05-04. Only one is in force at any moment.

**Clause identity vs clause version.** A clause identity is a stable key like
`01:12.1:a::1` — Title 01, Section 12.1, paragraph (a), default definitions
scope. A clause version is one row in the database with that key and a specific
validity interval. A single identity can have many versions over time.

**Temporal leakage.** The fraction of retrieved clauses that are not in force
on the query's `as_of` date. CHRONOS targets 0.00% by construction.

**Transition type.** The classification of the change between two consecutive
versions of a clause. Used for lineage reconstruction and for the timeline
visualization.

---

## Architecture

```
┌──────────────────┐
│  eCFR Git Clone  │  Nested git repository of the Electronic Code of
│  (corpus_ecfr/)  │  Federal Regulations, one markdown file per section,
└────────┬─────────┘  one commit per release.
         │
         │  git diff-tree --name-status -M
         │  git show <sha>:<path>
         ▼
┌──────────────────┐
│  Ingest Engine   │  Walks releases oldest→newest. Parses each section into
│  core/ingest.py  │  clause units. Classifies transitions. Maintains
└────────┬─────────┘  bitemporal rows and lineage.
         │
         ▼
┌──────────────────┐
│  PostgreSQL 16   │  clauses, sections, documents, clause_lineage
│  + pgvector      │  Partial unique index enforces one active version
│  Docker Compose  │  per clause identity.
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Query Engine    │  Point-in-time lookup, timeline reconstruction,
│  core/query.py   │  hybrid keyword + vector search under a temporal
└────────┬─────────┘  pre-filter.
         │
         ▼
┌──────────────────┐
│  FastAPI Layer   │  Eight REST endpoints: health, clauses-as-of, timeline,
│  api/main.py     │  search, search-baseline, answer, benchmark, llm-status.
└────────┬─────────┘
         │
         ├────────────────────────┐
         ▼                        ▼
┌──────────────────┐    ┌──────────────────┐
│  Grounded Answer │    │  React Frontend  │
│  Layer           │    │  React 18 + Vite │
│  core/answer.py  │    │  Tailwind + Zstd │
└────────┬─────────┘    └──────────────────┘
         │
         ▼
┌──────────────────┐
│  LLM Providers   │  Ollama (local, llama3.2:3b), Google Gemini,
│  core/llm.py     │  deterministic Mock. SHA-256 disk cache.
└──────────────────┘
```

---

## Data Model

Four tables. All are PostgreSQL, all use UUID primary keys, all enforce
temporal and referential integrity at write time.

### `documents`

Title-level registry. One row per CFR title (e.g. Title 01, Title 17).

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key |
| `title` | String(16) | Normalized title number, indexed |
| `label` | String(256) | Human-readable title name |

### `sections`

One row per CFR section, keyed by the pair `(title, section_number)`. Unique
constraint on that pair.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key |
| `document_id` | UUID | FK to `documents`, cascade delete |
| `title` | String(16) | |
| `section_number` | String(64) | |
| `part`, `chapter` | String | Structural metadata from directory path |
| `current_heading` | Text | Latest section heading |
| `is_range` | Boolean | True for `§§ 12.1–12.15` style sections |

### `clauses`

The bitemporal core. One row per clause **version**, not per clause identity.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key |
| `section_id` | UUID | FK to `sections` |
| `clause_key` | String(512) | Stable identity: `title:section:path:scope:flag` |
| `reconstructed_path` | String(256) | Human-readable path within the section |
| `depth` | Integer | Nesting level |
| `raw_text` | Text | Original extracted text |
| `normalized_text` | Text | Whitespace-normalized for hashing and search |
| `text_hash` | String(64) | SHA-256 of normalized text |
| `valid_from` | DateTime (tz-aware) | **Release date when this version became effective** |
| `valid_to` | DateTime (tz-aware), NULL | **Release date when superseded**, NULL if current |
| `transaction_time` | DateTime (tz-aware) | When the row was written |
| `is_active` | Boolean | True only for the current version |
| `embedding` | Vector(384) | Optional MiniLM sentence embedding |

**Indexes:**
- `(clause_key, valid_from, valid_to)` — supports the temporal predicate
- `text_hash` — for exact-equality detection during ingest
- `UNIQUE (clause_key) WHERE is_active IS TRUE` — **partial unique index**
  guaranteeing exactly one active version per clause identity at any time

### `clause_lineage`

One row per resolved transition. Records how each clause changed.

| Column | Type | Notes |
|---|---|---|
| `source_clause_id` | UUID, NULL | The prior version (NULL for ADD) |
| `target_clause_id` | UUID, NULL | The new version (NULL for DELETE) |
| `transition_type` | Enum | EXACT, COSMETIC, SUBSTANTIVE_EDIT, RENUMBER, SPLIT, MERGE, ADD, DELETE |
| `commit_sha` | String(40) | Originating release commit |
| `confidence_score` | Float | Shingle coverage for structural transitions |

---

## Backend

The backend is Python 3.11 with SQLAlchemy 2.0 over PostgreSQL 16 and pgvector.
Each module has one responsibility.

### `core/parser.py` — Section Splitter

Takes a markdown section file and produces a list of clause units. Handles
nested enumeration levels like `(a)`, `(b)`, `(1)`, `(i)`, `(A)` using a
stack-based placement algorithm. Recognizes mid-line enumerators of the form
`(b) *Caption.* (1) body…`. Emits one `Clause` per leaf and drops preamble
and citation-only lines.

### `core/normalizer.py` — Text Normalization

Idempotent normalization for hashing: converts CRLF and CR to LF, strips
trailing whitespace per line, drops editorial amendment-link paragraphs,
collapses blank-line runs. A separate `soft_normalize` collapses casing and
punctuation for cosmetic-equality comparisons.

### `core/temporal.py` — Release Date Parsing

Extracts `release: YYYY-MM-DD` from git commit subjects. Never reads author or
committer timestamps — those are backfill artifacts in the eCFR clone.

### `core/lineage.py` — Transition Classifier

Given two clause maps (old version, new version) keyed by `(scope, path)`,
classifies each change. Same key and same hash → EXACT. Same key, same soft
text → COSMETIC. Same key, different text → SUBSTANTIVE_EDIT with a shingle-
Jaccard confidence. Different path, same soft text → RENUMBER. One-to-many and
many-to-one reorganizations with ≥80% shingle coverage → SPLIT and MERGE.

### `core/ingest.py` — Historical Ingest Engine

Walks releases oldest→newest. For each release, reads the file delta with
`git diff-tree --name-status -M` and the changed blob with `git show`. Parses,
classifies transitions, closes prior versions by setting `valid_to`, inserts
new versions with `valid_from` set to the release date. Idempotent: tracks
processed commit SHAs in `clause_lineage` and skips on rerun.

### `core/query.py` — Temporal Query Engine

Three retrieval operations, all enforcing the temporal predicate:

1. `clauses_as_of(date)` — returns all clauses valid on a date, optionally
   filtered by title/section/path.
2. `timeline(clause_key)` — reconstructs version history with inbound and
   outbound lineage edges.
3. `hybrid_search(query, as_of, top_k)` — keyword (PostgreSQL `ts_rank`)
   or vector (cosine over 384-d MiniLM embeddings), both under the same
   temporal `WHERE` clause. Falls back to keyword when no embeddings exist.

### `core/answer.py` — Grounded Answer Layer

The bitemporal retrieval result feeds into a **frozen prompt template** shared
byte-for-byte by both modes (`chronos` and `unfiltered_prompted`). Only the
retrieved clause set differs. The LLM is called in JSON mode; if the response
cannot be parsed, the system retries once with a reminder to return only valid
JSON; if that also fails, the raw text is returned with
`parse_status: "failed"`. Every citation is verified against the retrieved
clause keys — fabricated keys are dropped and recorded. The response includes
`parse_failures`, `truncated`, `latency_ms`, and per-citation verification
status for downstream evaluation.

### `core/llm.py` — LLM Provider Layer

Three interchangeable providers behind a common protocol:

- **Ollama** — local inference via httpx. `num_ctx >= 8192`,
  `keep_alive = "30m"`, `stream = false`, JSON mode → `format: "json"`.
- **Google Gemini** — official GenAI SDK. JSON mode → `response_mime_type`.
- **Mock** — deterministic responses for tests. No network calls.

All providers share a SHA-256 disk cache keyed on
`(provider, model, json_mode, system, prompt)`. Exponential backoff on 429 and
5xx. Truncation is detected from `done_reason` (Ollama) or `finish_reason`
(Gemini) and propagated into `LLMResult.truncated`.

### `api/main.py` — FastAPI Service

Eight endpoints, all under `/api/v1`:

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Database and corpus status |
| GET | `/clauses/as-of` | Point-in-time section snapshot |
| GET | `/clauses/timeline` | Version history for one clause key |
| POST | `/search` | Hybrid temporal search |
| POST | `/search/baseline` | Same ranking, no temporal filter (for benchmarking) |
| POST | `/answer` | Grounded answer with verified citations |
| GET | `/benchmark` | Serves `eval/eval_results.json` |
| GET | `/llm/status` | LLM provider reachability and model status |

CORS is enabled for `localhost:5173` and `127.0.0.1:5173`.

---

## Frontend

React 18 + Vite + Tailwind + Zustand + Framer Motion. No external chart or
UI-component libraries — every Gantt chart, bar chart, and pipeline diagram is
a hand-built SVG. The design language is a retro-technical "Time-Machine
Archive" with custom CSS variables for the `ink`, `amber`, `ember`, `teal`,
`muted`, and `paper` palettes.

### Pages

**`/` — Split-Screen Proof.** The main workspace. Features a horizontal
`TimeScrubber` ruler across all historical releases. The left column shows
standard non-temporal retrieval (with leaked clauses struck through in red
and tagged `EXPIRED`); the right column shows CHRONOS with calm amber styling
and a `0 leaked — 100% in force` badge. Below the split view sits the
**AnswerCard** — a collapsible grounded-answer panel with a mode toggle
(`chronos` / `unfiltered_prompted`), verified citation chips, and metadata
footer. The `ProvenanceDrawer` slides in on click with the exact SQL predicate
and a copyable curl command.

**`/timeline` — Clause Timeline.** Version history for any clause key. A
hand-built SVG Gantt chart with transition-colored bars and open-ended arrows
for active versions. Below it, a word-level diff between any two versions
using the `diff` package.

**`/benchmark` — Evaluation Dashboard.** Reads `eval/eval_results.json` and
renders metric cards (Leakage, Hit@5, MRR, Wrong-Era Exposure, Latency) with
auto-discovered methods, two grouped bar charts, a per-case results table,
and a reproduction command block with a copy button.

**`/system` — Architecture & Scope.** Live health status, an animated SVG
pipeline diagram, the bitemporal schema with worked half-open-interval
examples, the full lineage taxonomy, and an honest scope disclosure.

### State Management

A single Zustand store (`useChronosStore`) tracks `as_of`, `query`, `top_k`,
`selected_clause_key`, `use_mock`, `answer_mode`, and backend health. Every
state change is mirrored into the URL query string so any view is shareable —
`?as_of=2018-06-01&query=...&answer_mode=unfiltered_prompted`.

### Mock Mode

Appending `?mock=true` to any URL — or clicking the Mock badge in the top bar
— switches the entire app to deterministic fixtures defined in
`src/mock/fixtures.ts`. No backend required. Used for demos when the live
stack is unavailable.

---

## The LLM Layer

The grounded answer layer is the newest part of the system. It runs on top of
retrieval; it does not replace it.

### Flow

1. Retrieve top-k clauses under the chosen mode (`chronos` uses the temporal
   pre-filter; `unfiltered_prompted` uses standard ranking).
2. Sort clauses by `valid_from` ascending, cap at ~6000 characters.
3. Format them into the **frozen prompt template**. The template is identical
   across both modes — only the `{clauses_block}` and the `As of date` line
   differ. This is enforced by a unit test asserting byte-equality of the
   rendered prompt across modes.
4. Call the LLM in JSON mode. On parse failure, retry once with an explicit
   reminder. On second failure, return the raw text with
   `parse_status: "failed"`.
5. Verify every citation against the retrieved clause keys. Drop fabrications.
6. Return the structured response with full metadata.

### Response Contract

```json
{
  "mode": "chronos",
  "as_of": "2018-06-01",
  "question": "Federal Register paper or microfiche copies",
  "answer": "...",
  "citations": ["01:12.1:a::1"],
  "abstained": false,
  "parse_status": "ok",
  "parse_failures": 0,
  "latency_ms": 4821.3,
  "provider": "ollama",
  "model": "llama3.2:3b",
  "truncated": false,
  "retrieved_clause_keys": ["..."],
  "citation_verification": [
    { "clause_key": "01:12.1:a::1", "verified": true }
  ]
}
```

### Why JSON Mode and Citation Verification

Small language models hallucinate citations readily. Two defenses:

1. **Constrained decoding** — Ollama's `format: "json"` forces the decoder to
   emit syntactically valid JSON. Gemini's `response_mime_type` does the same.
   Syntax is guaranteed; schema is not.
2. **Server-side citation filter** — every key in the `citations` array is
   checked against the retrieved set. A fabricated key is dropped before the
   response leaves the server. The `citation_verification` array records both
   the accepted and the dropped keys, so evaluation can report a fabrication
   rate.

The prompt also includes an explicit abstention path: if the retrieved clauses
do not contain the answer, the model is instructed to return
`{"abstained": true, "answer": "insufficient evidence", "citations": []}`.
This is a deliberate design choice — in legal research, an honest abstention is
strictly better than a confident but unverifiable claim.

---

## End-to-End Workflows

### Workflow 1 — Ingest a Title

```powershell
.\.venv\Scripts\python.exe -m scripts.ingest_title --title 01 --section 12.1
```

1. `title_root()` locates the title directory in `corpus_ecfr/`.
2. `list_release_commits()` enumerates commits whose subject matches
   `release: YYYY-MM-DD`, oldest first.
3. For each commit, `_relevant_entries()` filters the file delta to markdown
   sections that match the filter.
4. `show_blob()` reads each changed blob.
5. `parse_section()` splits the blob into clause units.
6. `resolve_transitions()` classifies each unit's transition against the
   currently active version.
7. `_close_clause()` sets `valid_to` on superseded versions.
8. `_insert_clause()` inserts new versions with `valid_from` set to the
   release date.
9. `_insert_lineage()` records the transition with its commit SHA and
   confidence.

Idempotent: the commit SHA is checked against `clause_lineage` on each pass,
so re-running an interrupted ingest resumes cleanly.

### Workflow 2 — Point-in-Time Query

```
POST /api/v1/search  { "query": "...", "as_of": "2018-06-01", "top_k": 5 }
```

1. FastAPI validates the request.
2. `TemporalQueryEngine.hybrid_search()` builds a SQL statement with the
   temporal predicate:

   ```sql
   WHERE valid_from <= '2018-06-01'
     AND (valid_to IS NULL OR valid_to > '2018-06-01')
   ```

3. If embeddings exist in scope, cosine distance is ranked; otherwise
   `ts_rank` keyword ranking runs.
4. Top-k clause hits are serialized and returned.

No clause outside the window can appear, regardless of the ranking function.

### Workflow 3 — Grounded Answer

```
POST /api/v1/answer  { "question": "...", "as_of": "2018-06-01", "mode": "chronos" }
```

1. Retrieval runs as in Workflow 2.
2. The retrieved clauses are formatted into the frozen prompt template.
3. The LLM provider is called in JSON mode.
4. Parse → verify citations → return structured response.
5. If the LLM abstained, the response carries `abstained: true` and the raw
   model output `insufficient evidence`.

---

## Project Layout

```
db/                    SQLAlchemy models + session factory
alembic/               Database migrations (pgvector extension, tables, indexes)
core/
  parser.py            Deterministic markdown → clause-unit splitter
  normalizer.py        Idempotent text normalization and SHA-256 hashing
  temporal.py          Release-date parsing from git commit subjects
  lineage.py           Transition classifier (8 types)
  ingest.py            Historical ingest engine
  query.py             Point-in-time, timeline, and hybrid search
  embeddings.py        Hashing and MiniLM embedding providers
  answer.py            Grounded answer synthesis with verified citations
  answer_retrieval.py  Adapter from answer layer to query engine
  llm.py               Provider layer (Ollama, Gemini, Mock) with disk cache
api/
  main.py              FastAPI app with eight endpoints
  deps.py              Dependency injection (session, query engine)
  schemas.py           Pydantic request/response models
frontend/              React 18 + Vite + Tailwind + Zustand SPA
  src/
    api/               HTTP client and TypeScript types
    components/        AnswerCard, ClauseCard, TimeScrubber, Gantt, etc.
    pages/             ProofPage, TimelinePage, BenchmarkPage, SystemPage
    store/             Zustand state with URL synchronization
    mock/              Deterministic fixtures for offline demo
    test/              Vitest suites
eval/
  cases.py             Hand-curated point-in-time queries
  generate_cases.py    DB-generated version-level ground truth
  benchmark.py         Multi-method evaluation runner
  eval_results.json    Latest benchmark output (served by /api/v1/benchmark)
scripts/
  ingest_title.py      CLI: ingest one title or section subset
  query_chronos.py     CLI: point-in-time lookup, search, timeline, embed
  dev.ps1              One-command dev launcher (Windows)
  dev.sh               One-command dev launcher (Linux/macOS)
  stop.ps1             Shutdown script
tests/                 Backend pytest suites (Phase 1–7)
corpus_ecfr/           Nested git clone of the eCFR public repository
docker-compose.yml     PostgreSQL 16 + pgvector container
```

---

## Setup

### Prerequisites

- Python 3.11 or newer
- Node.js 20 or newer
- Docker Desktop (or Docker Engine + Docker Compose)
- Git
- [Ollama](https://ollama.com/) for local LLM inference (optional — the app
  works without it, but the answer layer will be offline)

### First-Time Setup

```powershell
# Clone and enter the repository (corpus_ecfr is a nested clone — see its own README)
git clone <this-repo>
cd CHRONOS

# Python environment
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# Optional: semantic embeddings (384-d MiniLM)
# .\.venv\Scripts\python.exe -m pip install -e ".[embed]"

# Environment file
copy .env.example .env

# Pull the local LLM (one-time, ~2 GB)
ollama pull llama3.2:3b

# Ingest the pilot corpus
docker compose up -d
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.ingest_title --title 01 --section 12.1
```

### Environment Variables (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://chronos:chronos@127.0.0.1:5433/chronos` | PostgreSQL connection |
| `LLM_PROVIDER` | `ollama` | One of `ollama`, `gemini`, `mock`, `none` |
| `LLM_MODEL` | `llama3.2:3b` | Model name; must match an Ollama tag |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama daemon URL |
| `LLM_TIMEOUT_S` | `120` | Per-request timeout |
| `LLM_MAX_TOKENS` | `1024` | `num_predict` cap |
| `GEMINI_API_KEY` | (empty) | Only needed if `LLM_PROVIDER=gemini` |

### Frontend Environment (`frontend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_URL` | `http://127.0.0.1:8000` | FastAPI endpoint |
| `VITE_USE_MOCK` | `false` | Force mock mode on load |

> **Note:** host port `5433` is used by default because a local Windows
> PostgreSQL install commonly occupies `5432`. Container-internal port is
> unchanged.

---

## Running the Demo

### One Command

```powershell
.\scripts\dev.ps1
```

This script:

1. Warns if port 5433 is occupied by a non-Docker process
2. Checks whether Ollama is reachable; starts `ollama serve` in a new window
   if it isn't
3. Boots the PostgreSQL container via Docker Compose
4. Waits for `pg_isready` to return success
5. Applies Alembic migrations
6. Checks the `clauses` table and warns if empty
7. Installs frontend dependencies if `node_modules` is missing
8. Launches the backend and frontend in separate PowerShell windows
9. Polls both until they respond, then prints a green ready banner

When done:

```powershell
.\scripts\stop.ps1
```

### Manual Start

If you prefer four terminals:

```powershell
# Terminal 1
docker compose up -d

# Terminal 2
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000

# Terminal 3
ollama serve

# Terminal 4
cd frontend
npm run dev
```

Open `http://localhost:5173/`.

### 5-Minute Demo Path

1. **Open `/` at `as_of = 2018-06-01`.** Notice the split-screen comparison:
   the left column (Standard RAG) leaks future-dated clauses with red
   strikethrough; the right column (CHRONOS) shows `0 leaked — 100% in force`.
2. **Click `Why legitimate?`** on any right-column clause. The provenance
   drawer shows the exact SQL predicate and a copyable curl command.
3. **Scroll down and expand `Ask this corpus`.** Enter the question
   `Federal Register paper or microfiche copies`. Leave mode on `chronos` and
   click **Ask**. The AnswerCard returns either a cited answer or an
   `ABSTAINED` badge with `insufficient evidence` — both are legitimate.
4. **Toggle to `unfiltered_prompted`.** Click **Ask** again. The retrieved
   clause set changes; the prompt template stays identical.
5. **Navigate to `/timeline`.** Enter clause key `01:12.1:a::1`. Inspect the
   Gantt timeline and the word-level diff between the 2015 and 2022 versions.
6. **Navigate to `/benchmark`.** See the four-method comparison (CHRONOS,
   Standard RAG, Post-Filter, Soft Re-rank) with real numbers from
   `eval/eval_results.json`.
7. **Navigate to `/system`.** Confirm live health and inspect the bitemporal
   schema worked example.

---

## Testing

### Backend

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

49 tests across seven phases. No network calls to the LLM. No live database
dependency in the unit tests (integration tests skip when the DB is not
ready). Key coverage:

- Parser: nested enumerators, mid-line splits, definitions scope
- Normalizer: idempotence, hash stability, soft normalization
- Temporal: release-date parsing, half-open window
- Lineage: all eight transition types with synthetic fixtures
- Query: point-in-time correctness, hybrid ranking
- API: endpoint contracts with `TestClient`
- LLM provider: payload shape (`num_ctx`, `keep_alive`, `stream`), JSON mode,
  truncation flag propagation, cache round-trip
- Answer layer: happy path, retry-once-on-parse-failure, citation verification,
  byte-identical prompt across modes

### Frontend

```powershell
cd frontend
npm test
npm run build
```

24 tests across seven suites. Covers API client error handling, benchmark
parsing, leakage counter behavior, time-scrubber keyboard controls, word-diff
rendering, and the new AnswerCard states (collapsed, expanded, answered,
abstained, parse-failed, network-error).

---

## Evaluation and Results

`eval/benchmark.py` runs four retrieval methods over 26 point-in-time queries
(hand-curated plus DB-generated) and reports five metrics.

### Methods

- **standard** — rank over all versions, no temporal filter
- **post_filter** — rank over all versions, then discard out-of-window hits
- **soft_rerank** — TempRALM-style score blending (similarity + temporal proximity)
- **chronos** — pre-filter under the bitemporal predicate, then rank

### Metrics

- **leakage_rate** — fraction of returned clauses not in force on `as_of`
- **hit_at_k** — 1 if a correct in-force version appears in the top-k
- **reciprocal_rank** — reciprocal rank of the first correct in-force version
- **wrong_era_rate** — fraction of hits that are known wrong-era versions
- **latency_ms** — wall-clock per query

### Headline Results

| Method | Leakage | Hit@5 | MRR | Latency (ms) |
|---|---|---|---|---|
| Standard RAG | 44.42% | 0.960 | 0.760 | 3.7 |
| Post-Filter | 0.00% | 0.960 | 0.960 | 3.5 |
| Soft Re-rank | 11.35% | 1.000 | 0.980 | 4.7 |
| **CHRONOS** | **0.00%** | **1.000** | **0.968** | **4.1** |

CHRONOS reaches zero leakage with the highest Hit@5 and a latency within one
millisecond of the standard baseline. The temporal predicate is satisfied
through the composite index `(clause_key, valid_from, valid_to)`, so the query
planner does not add a table scan.

### Temporal-Window Audit

Across 28 clause identities and 38 total versions, the bitemporal store has
**0 gaps and 0 overlaps** in its validity windows — the data model is
contiguous, no clause disappears between versions, and no clause claims the
same date as another.

### Reproduction

```powershell
.\.venv\Scripts\python.exe -m eval.benchmark --top-k 5 --cases both --out eval/eval_results.json
```

The frontend's `/benchmark` page reads `eval/eval_results.json` directly
through `GET /api/v1/benchmark`.

---

## Scope and Limitations

CHRONOS is a research prototype and a capstone project, not a production
system. The scope disclosures are deliberate and are also visible on the
frontend's `/system` page.

- **Retrieval + grounded answer synthesis.** The LLM layer is optional; the
  retrieval engine runs independently and outputs verifiable JSON.
- **Pilot corpus.** Full ingest is demonstrated on Title 01 § 12.1 (35 clause
  versions across three releases) plus an anchor section in Title 17 (3
  versions). Title 34 § 12.1 was ingested but excluded from the audit because
  it is a range section with no enumerated clauses.
- **Local LLM.** The answer layer runs `llama3.2:3b` on CPU. On ambiguous
  queries it may abstain rather than commit to an answer. This is by design —
  abstention beats fabrication in a legal-research setting.
- **No ANN index.** Vector search uses brute-force cosine distance over the
  pre-filtered candidate set. This is fast for thousands of clauses but does
  not scale to millions without HNSW or IVF.
- **No authentication.** The API has no user model. It is designed to run on
  localhost for demo and evaluation.
- **Release date ≠ legal effective date in all cases.** Some rules have
  delayed effective dates not captured in the commit subject. The paper's
  methodology section documents this limitation.

---

## Future Work

- **Full CFR coverage.** Extend the ingest to all fifty titles to test the
  schema at production scale.
- **Approximate nearest-neighbor indexes.** Add HNSW or IVF to the vector
  path.
- **Reciprocal rank fusion.** Run keyword and vector searches in parallel and
  merge by rank position for improved ranking within the temporally valid
  candidate set.
- **Larger open-weight models.** Compare `llama3.1:8b` and larger against the
  3B configuration to separate capacity-driven abstention from deliberate
  abstention.
- **Statistical significance.** Report paired Wilcoxon signed-rank tests on
  per-case metrics for the CHRONOS-vs-Standard comparison.
- **Public evaluation harness.** Publish the benchmark suite as a reusable
  ground truth for temporal legal QA.

---

## Citation

If you use CHRONOS in academic work, cite:

```bibtex
@inproceedings{singh2026chronos,
  author    = {Amit Singh and Shashank Shekhar},
  title     = {Change History Retrieval Over Non-static Organizational Sources},
  booktitle = {IEEE Conference Proceedings},
  year      = {2026},
  institution = {Dayananda Sagar University},
}
```

---

*Built for the 7th-semester Capstone Project at Dayananda Sagar University,
Department of Computer Science and Engineering (Data Science).*