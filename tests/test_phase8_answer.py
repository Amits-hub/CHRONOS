"""Phase 8 tests — grounded answer synthesis. Zero network calls, no DB."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import uuid4

from core.answer import (
    ANSWER_PROMPT_TEMPLATE,
    answer_question,
    build_context_block,
    build_prompt,
)
from core.llm import LLMResult, MockLLMProvider
from core.query import ClauseHit


def _fake_hit(key: str = "01:12.1:a::1", text: str = "Paper or microfiche copies.",
              valid_from: str = "2015-12-18") -> ClauseHit:
    return ClauseHit(
        id=uuid4(),
        clause_key=key,
        section_id=uuid4(),
        title="01",
        section_number="12.1",
        reconstructed_path="a",
        raw_text=text,
        normalized_text=text,
        text_hash="h",
        valid_from=datetime.fromisoformat(valid_from).replace(tzinfo=timezone.utc),
        valid_to=None,
        is_active=True,
    )


def _stub_retriever(hits=None):
    hits = hits if hits is not None else [_fake_hit()]
    def _r(question, as_of, mode, top_k):
        return hits[:top_k]
    return _r


def test_happy_path_valid_json():
    mock = MockLLMProvider(responses=[
        json.dumps({"answer": "Paper or microfiche.",
                    "citations": ["01:12.1:a::1"], "abstained": False})
    ])
    out = answer_question("q", "2018-06-01", mode="chronos",
                          provider=mock, retriever=_stub_retriever())
    assert out["parse_status"] == "ok"
    assert out["parse_failures"] == 0
    assert out["citations"] == ["01:12.1:a::1"]
    assert out["abstained"] is False


def test_invalid_then_valid_retry():
    mock = MockLLMProvider(responses=[
        "this is not json",
        json.dumps({"answer": "Paper.", "citations": ["01:12.1:a::1"],
                    "abstained": False}),
    ])
    out = answer_question("q", "2018-06-01", mode="chronos",
                          provider=mock, retriever=_stub_retriever())
    assert out["parse_status"] == "ok"
    assert out["parse_failures"] == 1


def test_invalid_twice_returns_raw_failed_status():
    mock = MockLLMProvider(responses=["nope", "still nope"])
    out = answer_question("q", "2018-06-01", mode="chronos",
                          provider=mock, retriever=_stub_retriever())
    assert out["parse_status"] == "failed"
    assert out["parse_failures"] == 2
    assert out["abstained"] is False
    assert out["citations"] == []
    assert out["answer"] == "still nope"


def test_fabricated_citation_filtered():
    mock = MockLLMProvider(responses=[
        json.dumps({"answer": "yes",
                    "citations": ["99:99.9:z::1", "01:12.1:a::1"],
                    "abstained": False})
    ])
    out = answer_question("q", "2018-06-01", mode="chronos",
                          provider=mock, retriever=_stub_retriever())
    assert out["citations"] == ["01:12.1:a::1"]
    verif = {v["clause_key"]: v["verified"] for v in out["citation_verification"]}
    assert verif["99:99.9:z::1"] is False
    assert verif["01:12.1:a::1"] is True


def test_prompt_byte_identical_across_modes():
    seen = []

    class SpyProvider:
        provider_name = "spy"
        model_name = "spy"

        def generate(self, system, prompt, max_tokens=None,
                     bypass_cache=False, json_mode=False):
            seen.append((system, prompt, json_mode))
            return LLMResult(
                text='{"answer":"x","citations":[],"abstained":false}',
                model="spy", provider="spy", latency_ms=1.0, cached=False,
            )

    r = _stub_retriever()
    answer_question("q", "2018-06-01", mode="chronos",
                    provider=SpyProvider(), retriever=r)
    answer_question("q", "2018-06-01", mode="unfiltered_prompted",
                    provider=SpyProvider(), retriever=r)

    assert seen[0][0] == seen[1][0]   # same system prompt
    assert seen[0][1] == seen[1][1]   # same user prompt, byte-for-byte
    assert seen[0][2] is True and seen[1][2] is True  # both json_mode=True


def test_context_char_cap():
    many = [
        _fake_hit(key=f"01:12.1:{i}::1", text="x" * 500, valid_from="2020-01-01")
        for i in range(50)
    ]
    block = build_context_block(many, max_chars=6000)
    assert len(block) <= 6000
    assert "01:12.1:0::1" in block


def test_context_ordered_by_valid_from():
    hits = [
        _fake_hit(key="01:12.1:c::1", valid_from="2022-05-04"),
        _fake_hit(key="01:12.1:a::1", valid_from="2015-12-18"),
        _fake_hit(key="01:12.1:b::1", valid_from="2019-01-01"),
    ]
    mock = MockLLMProvider(responses=[
        json.dumps({"answer": "x", "citations": [], "abstained": False})
    ])
    out = answer_question("q", "2023-01-01", mode="chronos",
                          provider=mock, retriever=_stub_retriever(hits))
    # retrieved_clause_keys reflects the valid_from-sorted order
    assert out["retrieved_clause_keys"] == [
        "01:12.1:a::1", "01:12.1:b::1", "01:12.1:c::1",
    ]
    # Sanity: build_prompt materializes placeholders (the template itself
    # is a format string and legitimately contains "{as_of}").
    rendered = build_prompt("q", "2023-01-01", "clause block")
    assert "{as_of}" not in rendered
    assert "{clauses_block}" not in rendered
    assert "As of date: 2023-01-01" in rendered