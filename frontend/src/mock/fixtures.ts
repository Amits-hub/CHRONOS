import {
  ClauseOut,
  TimelineResponse,
  SearchResponse,
  BenchmarkResponse,
  HealthResponse,
} from '../api/types';
import type {
  AnswerResponse,
  LLMStatusResponse,
  AnswerMode,
} from '../api/types';
import { getTemporalTag } from '../utils/date';

export const MOCK_CLAUSE_KEY = '01:12.1:a::1';

export const MOCK_HEALTH: HealthResponse = {
  status: 'ok',
  database: 'up (MOCK)',
  clause_count: 42,
  detail: 'Running in frontend mock simulation mode',
};

export const MOCK_VERSIONS: ClauseOut[] = [
  {
    id: '11111111-1111-4111-a111-111111111111',
    clause_key: MOCK_CLAUSE_KEY,
    title: '01',
    section_number: '12.1',
    reconstructed_path: 'a',
    normalized_text:
      'Copies of the daily Federal Register in paper or microfiche form shall be distributed free of charge upon annual written requisition.',
    text_hash: '9f8e7d6c5b4a3120',
    valid_from: '2015-12-18T00:00:00Z',
    valid_to: '2022-05-04T00:00:00Z',
    is_active: false,
    score: 0.945,
    match_mode: 'vector',
    transaction_time: '2015-12-18T12:00:00Z',
  },
  {
    id: '22222222-2222-4222-a222-222222222222',
    clause_key: MOCK_CLAUSE_KEY,
    title: '01',
    section_number: '12.1',
    reconstructed_path: 'a',
    normalized_text:
      'Requests for subscriptions to the Federal Register may be made by official subscribers upon annual written justification.',
    text_hash: '8e7d6c5b4a31209f',
    valid_from: '2022-05-04T00:00:00Z',
    valid_to: '2022-12-29T00:00:00Z',
    is_active: false,
    score: 0.912,
    match_mode: 'vector',
    transaction_time: '2022-05-04T12:00:00Z',
  },
  {
    id: '33333333-3333-4333-a333-333333333333',
    clause_key: MOCK_CLAUSE_KEY,
    title: '01',
    section_number: '12.1',
    reconstructed_path: 'a',
    normalized_text:
      'Official subscription requests will expire at the end of each calendar year. The Federal Register is officially maintained and made available online by the Government Publishing Office at www.govinfo.gov.',
    text_hash: '7d6c5b4a31209f8e',
    valid_from: '2022-12-29T00:00:00Z',
    valid_to: null,
    is_active: true,
    score: 0.963,
    match_mode: 'vector',
    transaction_time: '2022-12-29T12:00:00Z',
  },
  {
    id: '44444444-4444-4444-a444-444444444444',
    clause_key: MOCK_CLAUSE_KEY,
    title: '01',
    section_number: '12.1',
    reconstructed_path: 'a',
    normalized_text:
      'Future distribution standards mandate verified zero-trust cryptographic distribution of certified electronic issues.',
    text_hash: '6c5b4a31209f8e7d',
    valid_from: '2026-01-01T00:00:00Z',
    valid_to: null,
    is_active: false,
    score: 0.88,
    match_mode: 'vector',
    transaction_time: '2025-01-01T12:00:00Z',
  },
];

export const MOCK_TIMELINE: TimelineResponse = {
  clause_key: MOCK_CLAUSE_KEY,
  version_count: 3,
  versions: [
    {
      clause: MOCK_VERSIONS[0],
      inbound: [],
      outbound: [
        {
          transition_type: 'SUBSTANTIVE_EDIT',
          commit_sha: 'e98f02a',
          confidence_score: 0.95,
          source_clause_id: MOCK_VERSIONS[0].id,
          target_clause_id: MOCK_VERSIONS[1].id,
          effective_date: '2022-05-04',
        },
      ],
    },
    {
      clause: MOCK_VERSIONS[1],
      inbound: [
        {
          transition_type: 'SUBSTANTIVE_EDIT',
          commit_sha: 'e98f02a',
          confidence_score: 0.95,
          source_clause_id: MOCK_VERSIONS[0].id,
          target_clause_id: MOCK_VERSIONS[1].id,
          effective_date: '2022-05-04',
        },
      ],
      outbound: [
        {
          transition_type: 'SUBSTANTIVE_EDIT',
          commit_sha: '4a1b89c',
          confidence_score: 0.98,
          source_clause_id: MOCK_VERSIONS[1].id,
          target_clause_id: MOCK_VERSIONS[2].id,
          effective_date: '2022-12-29',
        },
      ],
    },
    {
      clause: MOCK_VERSIONS[2],
      inbound: [
        {
          transition_type: 'SUBSTANTIVE_EDIT',
          commit_sha: '4a1b89c',
          confidence_score: 0.98,
          source_clause_id: MOCK_VERSIONS[1].id,
          target_clause_id: MOCK_VERSIONS[2].id,
          effective_date: '2022-12-29',
        },
      ],
      outbound: [],
    },
  ],
};

export const MOCK_BENCHMARK: BenchmarkResponse = {
  generated_at: '2026-09-18T05:09:54.065447+00:00',
  top_k: 5,
  mode: 'keyword',
  embedder: 'HashingEmbeddingProvider',
  case_count: 6,
  summary: {
    chronos_avg_hallucination_rate: 0.0,
    standard_avg_hallucination_rate: 0.43333333333333335,
    chronos_avg_precision_at_k: 0.16666666666666666,
    standard_avg_precision_at_k: 0.16666666666666666,
  },
  methods: {
    chronos: {
      avg_leakage_rate: 0.0,
      avg_hit_at_k: 1.0,
      avg_reciprocal_rank: 0.968,
      avg_wrong_era_rate: 0.0,
      avg_key_precision_at_k: 0.22307692307692312,
      avg_latency_ms: 3.88,
    },
    standard: {
      avg_leakage_rate: 0.44423076923076926,
      avg_hit_at_k: 1.0,
      avg_reciprocal_rank: 0.78,
      avg_wrong_era_rate: 0.008333333333333333,
      avg_key_precision_at_k: 0.19423076923076926,
      avg_latency_ms: 2.79,
    },
    post_filter: {
      avg_leakage_rate: 0.0,
      avg_hit_at_k: 1.0,
      avg_reciprocal_rank: 0.98,
      avg_wrong_era_rate: 0.0,
      avg_key_precision_at_k: 0.4333333333333333,
      avg_latency_ms: 2.55,
    },
    soft_rerank: {
      avg_leakage_rate: 0.11346153846153847,
      avg_hit_at_k: 1.0,
      avg_reciprocal_rank: 0.9533333333333333,
      avg_wrong_era_rate: 0.008333333333333333,
      avg_key_precision_at_k: 0.19423076923076926,
      avg_latency_ms: 2.9,
    },
  },
  cases: [
    {
      case_id: 'pre_paper_distribution',
      as_of: '2018-06-01',
      query: 'Copies of the daily Federal Register in paper or microfiche',
      chronos_hits: 5,
      standard_hits: 5,
      chronos_hallucination_rate: 0.0,
      standard_hallucination_rate: 0.4,
      chronos_precision_at_k: 0.2,
      standard_precision_at_k: 0.2,
      chronos_keys: ['01:12.1:a::1', '01:12.1:e::1', '01:12.1:a.5::1', '01:12.1:a.1::1', '01:12.1:d::1'],
      standard_keys: ['01:12.1:a::1', '01:12.1:c.3::1', '01:12.1:g::1', '01:12.1:e::1', '01:12.1:a.5::1'],
      results: {
        chronos: { hits: 5, leakage_rate: 0.0, hit_at_k: 1.0, reciprocal_rank: 1.0, wrong_era_rate: 0.0, key_precision_at_k: 0.2, latency_ms: 6.12 },
        standard: { hits: 5, leakage_rate: 0.4, hit_at_k: 1.0, reciprocal_rank: 1.0, wrong_era_rate: 0.0, key_precision_at_k: 0.2, latency_ms: 4.1 },
        post_filter: { hits: 3, leakage_rate: 0.0, hit_at_k: 1.0, reciprocal_rank: 1.0, wrong_era_rate: 0.0, key_precision_at_k: 0.33, latency_ms: 2.71 },
        soft_rerank: { hits: 5, leakage_rate: 0.4, hit_at_k: 1.0, reciprocal_rank: 1.0, wrong_era_rate: 0.0, key_precision_at_k: 0.2, latency_ms: 2.49 },
      },
    },
    {
      case_id: 'post_online_register',
      as_of: '2023-01-01',
      query: 'Federal Register officially maintained online Government Publishing Office',
      chronos_hits: 5,
      standard_hits: 5,
      chronos_hallucination_rate: 0.0,
      standard_hallucination_rate: 0.4,
      chronos_precision_at_k: 0.2,
      standard_precision_at_k: 0.2,
      chronos_keys: ['01:12.1:a::1', '01:12.1:c.1::1', '01:12.1:g::1', '01:12.1:b.1::1', '01:12.1:f::1'],
      standard_keys: ['01:12.1:a::1', '01:12.1:c.1::1', '01:12.1:a.5::1', '01:12.1:g::1', '01:12.1:e::1'],
    },
    {
      case_id: 'pre_members_of_congress',
      as_of: '2019-01-15',
      query: 'Members of Congress copies of each daily issue Federal Register',
      chronos_hits: 5,
      standard_hits: 5,
      chronos_hallucination_rate: 0.0,
      standard_hallucination_rate: 0.4,
      chronos_precision_at_k: 0.2,
      standard_precision_at_k: 0.2,
      chronos_keys: ['01:12.1:a.1::1', '01:12.1:a::1', '01:12.1:d::1', '01:12.1:e::1', '01:12.1:a.5::1'],
      standard_keys: ['01:12.1:c.3::1', '01:12.1:a.1::1', '01:12.1:a::1', '01:12.1:f::1', '01:12.1:d::1'],
    },
    {
      case_id: 'post_subscription_requests',
      as_of: '2022-12-01',
      query: 'Requests for subscriptions to the Federal Register may be made',
      chronos_hits: 5,
      standard_hits: 5,
      chronos_hallucination_rate: 0.0,
      standard_hallucination_rate: 0.4,
      chronos_precision_at_k: 0.2,
      standard_precision_at_k: 0.2,
      chronos_keys: ['01:12.1:b::1', '01:12.1:d.1::1', '01:12.1:e.1::1', '01:12.1:e.2::1', '01:12.1:g::1'],
      standard_keys: ['01:12.1:b::1', '01:12.1:d.1::1', '01:12.1:b.1::1', '01:12.1:a.5::1', '01:12.1:e.1::1'],
    },
    {
      case_id: 'post_subscription_expiry',
      as_of: '2023-06-01',
      query: 'official subscription requests will expire at the end of each calendar year',
      chronos_hits: 5,
      standard_hits: 5,
      chronos_hallucination_rate: 0.0,
      standard_hallucination_rate: 0.0,
      chronos_precision_at_k: 0.2,
      standard_precision_at_k: 0.2,
      chronos_keys: ['01:12.1:b.2.ii::1', '01:12.1:b.2::1', '01:12.1:c::1', '01:12.1:b.2.iii::1', '01:12.1:c.1::1'],
      standard_keys: ['01:12.1:b.2.ii::1', '01:12.1:b.2::1', '01:12.1:c::1', '01:12.1:c.1::1', '01:12.1:b.2.iii::1'],
    },
    {
      case_id: 'pre_excludes_future_leaf',
      as_of: '2020-03-01',
      query: 'Will not automatically continue into a new calendar year',
      chronos_hits: 5,
      standard_hits: 5,
      chronos_hallucination_rate: 0.0,
      standard_hallucination_rate: 1.0,
      chronos_precision_at_k: 0.0,
      standard_precision_at_k: 0.0,
      chronos_keys: ['01:12.1:a.1::1', '01:12.1:a.2::1', '01:12.1:a.3::1', '01:12.1:a.4::1', '01:12.1:a.5::1'],
      standard_keys: ['01:12.1:b.2.iii::1', '01:12.1:b.2.ii::1', '01:12.1:e.3::1', '01:12.1:d.2::1', '01:12.1:c::1'],
    },
  ],
};

/**
 * Generate mock search response for CHRONOS (pre-filtered by temporal validity)
 */
export function getMockChronosSearch(query: string, asOf: string, topK: number = 5): SearchResponse {
  // Only return versions where getTemporalTag(v.valid_from, v.valid_to, asOf) === 'VALID'
  const valid = MOCK_VERSIONS.filter((v) => getTemporalTag(v.valid_from, v.valid_to, asOf) === 'VALID');

  return {
    query,
    as_of: asOf,
    top_k: topK,
    title: '01',
    section: '12.1',
    count: valid.length,
    hits: valid.slice(0, topK),
    metadata: {
      match_modes: ['vector'],
      force_keyword: false,
      is_mock: true,
    },
  };
}

/**
 * Generate mock baseline search (NO temporal filter; returns expired and future versions too)
 */
export function getMockBaselineSearch(query: string, asOf: string, topK: number = 5): SearchResponse {
  // Return mixed versions across all time, including expired and future ones
  return {
    query,
    as_of: asOf,
    top_k: topK,
    title: '01',
    section: '12.1',
    count: MOCK_VERSIONS.length,
    hits: MOCK_VERSIONS.slice(0, topK),
    metadata: {
      match_modes: ['vector'],
      force_keyword: false,
      baseline: true,
      is_mock: true,
    },
  };
}

export const MOCK_LLM_STATUS: LLMStatusResponse = {
  provider: 'ollama',
  model: 'llama3.2:3b',
  reachable: true,
  cache_path: 'core/llm_cache.jsonl',
  ping_latency_ms: 246.2,
  available_models: ['llama3.2:3b'],
  model_loaded: true,
  error: null,
};

/**
 * Deterministic mock for POST /api/v1/answer.
 * Mirrors the backend's contract: chronos retrieves only in-force clauses,
 * unfiltered_prompted may leak post-2022 text.
 */
export function getMockAnswer(
  question: string,
  asOf: string,
  mode: AnswerMode,
  topK: number = 5
): AnswerResponse {
  const retrieved =
    mode === 'chronos'
      ? getMockChronosSearch(question, asOf, topK).hits
      : getMockBaselineSearch(question, asOf, topK).hits;
  const retrievedKeys = retrieved.map((h) => h.clause_key);

  // Deterministic decision: if the query is about paper or microfiche and
  // as_of is before the 2022 rewrite, the 2015 clause is present — answer.
  // Otherwise abstain, matching the small-model behaviour we observed live.
  const lower = question.toLowerCase();
  const isPaperQuery = lower.includes('paper') || lower.includes('microfiche');
  const beforeRewrite = asOf < '2022-05-04';

  if (isPaperQuery && beforeRewrite && mode === 'chronos') {
    const cited = retrievedKeys.find((k) => k.startsWith('01:12.1:a::1'));
    return {
      mode,
      as_of: asOf,
      question,
      answer:
        'Copies of the daily Federal Register in paper or microfiche form shall be made available to the following without charge.',
      citations: cited ? [cited] : [],
      abstained: false,
      parse_status: 'ok',
      parse_failures: 0,
      latency_ms: 4821.3,
      provider: 'mock',
      model: 'mock-chronos',
      truncated: false,
      retrieved_clause_keys: retrievedKeys,
      citation_verification: cited
        ? [{ clause_key: cited, verified: true }]
        : [],
    };
  }

  // Default mock: honest abstention.
  return {
    mode,
    as_of: asOf,
    question,
    answer: 'insufficient evidence',
    citations: [],
    abstained: true,
    parse_status: 'ok',
    parse_failures: 0,
    latency_ms: 3912.7,
    provider: 'mock',
    model: 'mock-chronos',
    truncated: false,
    retrieved_clause_keys: retrievedKeys,
    citation_verification: [],
  };
}