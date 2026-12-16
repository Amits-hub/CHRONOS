"""Pydantic request/response models for the CHRONOS REST API."""

from __future__ import annotations
from typing import Literal
from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    database: str
    clause_count: int | None = None
    detail: str | None = None


class ClauseOut(BaseModel):
    id: UUID
    clause_key: str
    title: str
    section_number: str
    reconstructed_path: str
    normalized_text: str
    text_hash: str
    valid_from: datetime
    valid_to: datetime | None
    is_active: bool
    score: float | None = None
    match_mode: str | None = None
    transaction_time: datetime | None = None


class AsOfResponse(BaseModel):
    as_of: date
    title: str
    section: str
    count: int
    clauses: list[ClauseOut]


class TimelineEdgeOut(BaseModel):
    transition_type: str
    commit_sha: str
    confidence_score: float
    source_clause_id: UUID | None
    target_clause_id: UUID | None
    effective_date: date | None = None


class TimelineVersionOut(BaseModel):
    clause: ClauseOut
    inbound: list[TimelineEdgeOut]
    outbound: list[TimelineEdgeOut]


class TimelineResponse(BaseModel):
    clause_key: str
    version_count: int
    versions: list[TimelineVersionOut]


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Natural-language search text")
    as_of: date = Field(..., description="Point-in-time legal effective date")
    top_k: int = Field(5, ge=1, le=50)
    title: str = "01"
    section: str | None = None
    force_keyword: bool = False


class SearchResponse(BaseModel):
    query: str
    as_of: date
    top_k: int
    title: str
    section: str | None
    count: int
    hits: list[ClauseOut]
    metadata: dict[str, Any] = Field(default_factory=dict)

class AnswerRequest(BaseModel):
    question: str = Field(..., min_length=1)
    as_of: date
    mode: Literal["chronos", "unfiltered_prompted"] = "chronos"
    top_k: int = Field(5, ge=1, le=20)


class CitationVerification(BaseModel):
    clause_key: str
    verified: bool


class AnswerResponse(BaseModel):
    mode: str
    as_of: date
    question: str
    answer: str
    citations: list[str]
    abstained: bool
    parse_status: str
    parse_failures: int
    latency_ms: float
    provider: str
    model: str
    truncated: bool
    retrieved_clause_keys: list[str]
    citation_verification: list[CitationVerification]


class LLMStatusResponse(BaseModel):
    provider: str
    model: str
    reachable: bool
    cache_path: str | None = None
    ping_latency_ms: float | None = None
    available_models: list[str] | None = None
    model_loaded: bool | None = None
    error: str | None = None
