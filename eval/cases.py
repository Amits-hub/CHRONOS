"""Ground-truth historical queries for Title 01 §12.1 temporal RAG eval."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class EvalCase:
    """One point-in-time regulatory question with expected clause keys."""

    id: str
    query: str
    as_of: date
    title: str
    section: str
    # Clause keys that are both temporally valid and topically relevant.
    relevant_keys: frozenset[str]
    # Optional substring that must appear in a correct answer (extra check).
    must_contain: str | None = None
    # Substring that indicates a wrong-era hallucination if retrieved.
    must_not_contain: str | None = None

    # Version-level ground truth for generated cases (clause row UUIDs as strings).
    relevant_ids: frozenset[str] = frozenset()
    forbidden_ids: frozenset[str] = frozenset()


# Derived from live Title 01 §12.1 ingest: rewrite boundary 2022-05-04.
EVAL_CASES: list[EvalCase] = [
    EvalCase(
        id="pre_paper_distribution",
        query="Copies of the daily Federal Register in paper or microfiche",
        as_of=date(2018, 6, 1),
        title="01",
        section="12.1",
        relevant_keys=frozenset({"01:12.1:a::1"}),
        must_contain="paper or microfiche",
        must_not_contain="officially maintained online",
    ),
    EvalCase(
        id="post_online_register",
        query="Federal Register officially maintained online Government Publishing Office",
        as_of=date(2023, 1, 1),
        title="01",
        section="12.1",
        relevant_keys=frozenset({"01:12.1:a::1"}),
        must_contain="officially maintained online",
        must_not_contain="paper or microfiche",
    ),
    EvalCase(
        id="pre_members_of_congress",
        query="Members of Congress copies of each daily issue Federal Register",
        as_of=date(2019, 1, 15),
        title="01",
        section="12.1",
        relevant_keys=frozenset({"01:12.1:a.1::1"}),
        must_contain="Members of Congress",
        must_not_contain=None,
    ),
    EvalCase(
        id="post_subscription_requests",
        query="Requests for subscriptions to the Federal Register may be made",
        as_of=date(2022, 12, 1),
        title="01",
        section="12.1",
        relevant_keys=frozenset({"01:12.1:b::1"}),
        must_contain="subscriptions to the Federal Register",
        must_not_contain="Requisitions for quantity overruns of specific issues to be paid for",
    ),
    EvalCase(
        id="post_subscription_expiry",
        query="official subscription requests will expire at the end of each calendar year",
        as_of=date(2023, 6, 1),
        title="01",
        section="12.1",
        relevant_keys=frozenset({"01:12.1:b.2.ii::1"}),
        must_contain="expire at the end of each calendar year",
        must_not_contain=None,
    ),
    EvalCase(
        id="pre_excludes_future_leaf",
        query="Will not automatically continue into a new calendar year",
        as_of=date(2020, 3, 1),
        title="01",
        section="12.1",
        # This text only exists after 2022 rewrite — no relevant pre-era key.
        relevant_keys=frozenset(),
        must_contain=None,
        must_not_contain="Will not automatically continue into a new calendar year",
    ),
]
