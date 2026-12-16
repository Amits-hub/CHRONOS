/**
 * TypeScript API definitions mirroring FastAPI schemas in api/schemas.py
 */

export interface HealthResponse {
  status: string;
  database: string;
  clause_count?: number | null;
  detail?: string | null;
}

export interface ClauseOut {
  id: string;
  clause_key: string;
  title: string;
  section_number: string;
  reconstructed_path: string;
  normalized_text: string;
  text_hash: string;
  valid_from: string; // ISO string
  valid_to: string | null; // ISO string or null
  is_active: boolean;
  score?: number | null;
  match_mode?: string | null;
  transaction_time?: string | null; // ISO string or null
}

export interface AsOfResponse {
  as_of: string;
  title: string;
  section: string;
  count: number;
  clauses: ClauseOut[];
}

export interface TimelineEdgeOut {
  transition_type: string;
  commit_sha: string;
  confidence_score: number;
  source_clause_id: string | null;
  target_clause_id: string | null;
  effective_date?: string | null;
}

export interface TimelineVersionOut {
  clause: ClauseOut;
  inbound: TimelineEdgeOut[];
  outbound: TimelineEdgeOut[];
}

export interface TimelineResponse {
  clause_key: string;
  version_count: number;
  versions: TimelineVersionOut[];
}

export interface SearchRequest {
  query: string;
  as_of: string; // YYYY-MM-DD
  top_k?: number;
  title?: string;
  section?: string | null;
  force_keyword?: boolean;
}

export interface SearchResponse {
  query: string;
  as_of: string;
  top_k: number;
  title: string;
  section: string | null;
  count: number;
  hits: ClauseOut[];
  metadata: {
    match_modes?: string[];
    force_keyword?: boolean;
    baseline?: boolean;
    [key: string]: unknown;
  };
}

export interface BenchmarkMethodSummary {
  avg_leakage_rate?: number | null;
  avg_hit_at_k?: number | null;
  avg_reciprocal_rank?: number | null;
  avg_wrong_era_rate?: number | null;
  avg_key_precision_at_k?: number | null;
  avg_latency_ms?: number | null;
  [key: string]: unknown;
}

export interface BenchmarkCaseResult {
  hits?: number;
  leakage_rate?: number | null;
  hit_at_k?: number | null;
  reciprocal_rank?: number | null;
  wrong_era_rate?: number | null;
  key_precision_at_k?: number | null;
  latency_ms?: number | null;
  clause_keys?: string[];
  valid_on_as_of?: boolean[];
  [key: string]: unknown;
}

export interface BenchmarkSummary {
  chronos_avg_hallucination_rate?: number | null;
  standard_avg_hallucination_rate?: number | null;
  chronos_avg_precision_at_k?: number | null;
  standard_avg_precision_at_k?: number | null;
  [key: string]: unknown;
}

export interface BenchmarkCase {
  case_id: string;
  as_of: string;
  query: string;
  chronos_hits?: number;
  standard_hits?: number;
  chronos_hallucination_rate?: number;
  standard_hallucination_rate?: number;
  chronos_precision_at_k?: number;
  standard_precision_at_k?: number;
  chronos_keys?: string[];
  standard_keys?: string[];
  results?: Record<string, BenchmarkCaseResult>;
  [key: string]: unknown;
}

export interface BenchmarkResponse {
  generated_at?: string;
  top_k?: number;
  mode?: string;
  embedder?: string;
  case_count: number;
  summary?: BenchmarkSummary;
  methods?: Record<string, BenchmarkMethodSummary>;
  cases: BenchmarkCase[];
  [key: string]: unknown;
}

export type TemporalTag = 'VALID' | 'EXPIRED' | 'FUTURE';

export type LineageTransitionType =
  | 'EXACT'
  | 'COSMETIC'
  | 'SUBSTANTIVE_EDIT'
  | 'RENUMBER'
  | 'SPLIT'
  | 'MERGE'
  | 'ADD'
  | 'DELETE';

export type AnswerMode = 'chronos' | 'unfiltered_prompted';

export interface AnswerRequest {
  question: string;
  as_of: string; // YYYY-MM-DD
  mode: AnswerMode;
  top_k?: number;
}

export interface CitationVerification {
  clause_key: string;
  verified: boolean;
}

export type ParseStatus = 'ok' | 'failed';

export interface AnswerResponse {
  mode: AnswerMode;
  as_of: string;
  question: string;
  answer: string;
  citations: string[];
  abstained: boolean;
  parse_status: ParseStatus;
  parse_failures: number;
  latency_ms: number;
  provider: string;
  model: string;
  truncated: boolean;
  retrieved_clause_keys: string[];
  citation_verification: CitationVerification[];
}

export interface LLMStatusResponse {
  provider: string;
  model: string;
  reachable: boolean;
  cache_path?: string | null;
  ping_latency_ms?: number | null;
  available_models?: string[] | null;
  model_loaded?: boolean | null;
  error?: string | null;
}