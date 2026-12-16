"""CHRONOS ingestion, normalization, and temporal query core."""

from core.ingest import IngestEngine, IngestStats, parse_section_units
from core.lineage import ClauseUnit, Transition, resolve_transitions
from core.normalizer import normalize_text, soft_normalize, text_hash
from core.parser import Clause, ParseResult, make_clause_key, parse_section
from core.query import TemporalQueryEngine, temporal_validity_clause
from core.temporal import parse_release_subject, release_date_from_commit

__all__ = [
    "Clause",
    "ClauseUnit",
    "IngestEngine",
    "IngestStats",
    "ParseResult",
    "TemporalQueryEngine",
    "Transition",
    "make_clause_key",
    "normalize_text",
    "parse_release_subject",
    "parse_section",
    "parse_section_units",
    "release_date_from_commit",
    "resolve_transitions",
    "soft_normalize",
    "temporal_validity_clause",
    "text_hash",
]
