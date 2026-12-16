"""Grounded answer synthesis over temporally retrieved clauses.

FROZEN PROMPT TEMPLATE — do not edit after observing M2 results.
Both retrieval modes ("chronos" and "unfiltered_prompted") use the SAME
template with the SAME as_of sentence. Only the retrieved clause set differs.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Callable, Sequence

from core.llm import LLMProvider, LLMResult, get_llm_provider
from core.query import ClauseHit

MAX_CONTEXT_CHARS = 6000
DEFAULT_TOP_K = 5
RETRY_REMINDER = "Return only valid JSON"

# --- FROZEN TEMPLATE -------------------------------------------------------
ANSWER_SYSTEM_PROMPT = (
    "You are a careful legal-research assistant. You answer strictly from the "
    "supplied regulatory clauses and never invent citations."
)

ANSWER_PROMPT_TEMPLATE = """Answer the question using ONLY the clauses listed below.

Rules:
- Use only the listed clauses as evidence.
- In "citations", list the clause keys you relied on, copied exactly as shown in brackets.
- If the clauses do not contain the answer, set "abstained" to true and set "answer" to "insufficient evidence".
- Return ONLY a JSON object with exactly these keys: "answer" (string), "citations" (array of strings), "abstained" (boolean).
- Do not add any text outside the JSON object.

As of date: {as_of}

Clauses (in valid_from order):
{clauses_block}

Question: {question}
"""
# ---------------------------------------------------------------------------

Retriever = Callable[[str, str, str, int], list[ClauseHit]]


def _format_clause(h: ClauseHit) -> str:
    vf = h.valid_from.date().isoformat() if h.valid_from else "?"
    return f"[{h.clause_key}] (valid_from: {vf})\n{(h.normalized_text or '').strip()}"


def build_context_block(
    clauses: Sequence[ClauseHit], max_chars: int = MAX_CONTEXT_CHARS
) -> str:
    """Render clauses in the order given (caller must supply valid_from order)."""
    parts: list[str] = []
    used = 0
    for h in clauses:
        block = _format_clause(h)
        if parts and used + len(block) + 2 > max_chars:
            break
        parts.append(block)
        used += len(block) + 2
    return "\n\n".join(parts)


def build_prompt(question: str, as_of: str, clauses_block: str) -> str:
    return ANSWER_PROMPT_TEMPLATE.format(
        question=question.strip(),
        as_of=as_of,
        clauses_block=clauses_block,
    )


_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _extract_json(text: str) -> dict[str, Any] | None:
    """Tolerate fences / prose wrappers, but only accept a JSON object."""
    if not text:
        return None
    candidates = [text.strip()]
    m = _JSON_FENCE_RE.search(text)
    if m:
        candidates.append(m.group(1).strip())
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(text[start : end + 1])
    for c in candidates:
        try:
            obj = json.loads(c)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(obj, dict):
            return obj
    return None


def answer_question(
    question: str,
    as_of: str,
    *,
    mode: str = "chronos",
    top_k: int = DEFAULT_TOP_K,
    provider: LLMProvider | None = None,
    retriever: Retriever | None = None,
    max_context_chars: int = MAX_CONTEXT_CHARS,
) -> dict[str, Any]:
    """Retrieve clauses, ask the LLM in JSON mode, verify citations.

    mode: "chronos" | "unfiltered_prompted"
    """
    if mode not in ("chronos", "unfiltered_prompted"):
        raise ValueError(f"Unknown mode: {mode}")
    if retriever is None:
        raise ValueError(
            "retriever is required — pass make_retriever(session, mode) "
            "from core.answer_retrieval"
        )
    if provider is None:
        provider = get_llm_provider()

    hits = list(retriever(question, as_of, mode, top_k))
    # Enforce valid_from ascending order in BOTH modes.
    hits.sort(key=lambda h: (h.valid_from is None, h.valid_from))
    hits = hits[:top_k]

    clauses_block = build_context_block(hits, max_context_chars)
    prompt = build_prompt(question, as_of, clauses_block)

    t0 = time.perf_counter()
    parse_failures = 0

    res: LLMResult = provider.generate(
        system=ANSWER_SYSTEM_PROMPT, prompt=prompt, json_mode=True
    )
    parsed = _extract_json(res.text)

    if parsed is None:
        parse_failures += 1
        retry_prompt = prompt.rstrip() + "\n\n" + RETRY_REMINDER + "\n"
        res = provider.generate(
            system=ANSWER_SYSTEM_PROMPT,
            prompt=retry_prompt,
            json_mode=True,
            bypass_cache=True,  # never serve a cached bad answer on retry
        )
        parsed = _extract_json(res.text)

    retrieved_keys = [h.clause_key for h in hits]
    allowed = set(retrieved_keys)

    # --- both attempts produced non-JSON: raw text, parse_status="failed" ---
    if parsed is None:
        parse_failures += 1
        latency_ms = round(res.latency_ms, 2)
        return {
            "mode": mode,
            "as_of": as_of,
            "question": question,
            "answer": res.text,
            "citations": [],
            "abstained": False,
            "parse_status": "failed",
            "parse_failures": parse_failures,
            "latency_ms": latency_ms,
            "provider": res.provider,
            "model": res.model,
            "truncated": bool(res.truncated),
            "retrieved_clause_keys": retrieved_keys,
            "citation_verification": [],
        }

    answer_text = str(parsed.get("answer", "")).strip()
    abstained_flag = bool(parsed.get("abstained", False))
    raw_citations = parsed.get("citations", []) or []
    if not isinstance(raw_citations, list):
        raw_citations = []

    # Reconcile the two signals. If either the flag or the text says
    # "abstention", force the whole response into a consistent state.
    _text_is_abstention = (
        answer_text.lower().rstrip(".").strip() == "insufficient evidence"
    )
    abstained = abstained_flag or _text_is_abstention
    if abstained:
        answer_text = "insufficient evidence"
        raw_citations = []

        kept: list[str] = []
        verified: list[dict[str, Any]] = []
        for cite in raw_citations:
            key = str(cite).strip()
            ok = key in allowed
            verified.append({"clause_key": key, "verified": ok})
            if ok and key not in kept:
                kept.append(key)

        latency_ms = round(res.latency_ms, 2)
        return {
            "mode": mode,
            "as_of": as_of,
            "question": question,
            "answer": answer_text,
            "citations": kept,
            "abstained": abstained,
            "parse_status": "ok",
            "parse_failures": parse_failures,
            "latency_ms": latency_ms,
            "provider": res.provider,
            "model": res.model,
            "truncated": bool(res.truncated),
            "retrieved_clause_keys": retrieved_keys,
            "citation_verification": verified,
        }

    kept: list[str] = []
    verified: list[dict[str, Any]] = []
    for cite in raw_citations:
        key = str(cite).strip()
        ok = key in allowed
        verified.append({"clause_key": key, "verified": ok})
        if ok and key not in kept:
            kept.append(key)

    latency_ms = round(res.latency_ms, 2)
    return {
        "mode": mode,
        "as_of": as_of,
        "question": question,
        "answer": answer_text,
        "citations": kept,
        "abstained": abstained,
        "parse_status": "ok",
        "parse_failures": parse_failures,
        "latency_ms": latency_ms,
        "provider": res.provider,
        "model": res.model,
        "truncated": bool(res.truncated),
        "retrieved_clause_keys": retrieved_keys,
        "citation_verification": verified,
    }