import {
  AnswerRequest,
  AnswerResponse,
  AsOfResponse,
  BenchmarkResponse,
  HealthResponse,
  LLMStatusResponse,
  SearchRequest,
  SearchResponse,
  TimelineResponse,
} from './types';

import {
  MOCK_BENCHMARK,
  MOCK_HEALTH,
  MOCK_LLM_STATUS,
  MOCK_TIMELINE,
  getMockAnswer,
  getMockBaselineSearch,
  getMockChronosSearch,
} from '../mock/fixtures';

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, message: string, detail?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail || message;
  }
}

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

/**
 * Builds curl command string for debugging or reproduction
 */
export function buildCurlCommand(
  path: string,
  options: { method?: string; body?: unknown; headers?: Record<string, string> } = {}
): string {
  const method = options.method || 'GET';
  const url = `${API_BASE_URL}${path}`;
  const parts = [`curl -X ${method}`, `'${url}'`];

  if (options.body) {
    parts.push("-H 'Content-Type: application/json'");
    parts.push(`-d '${JSON.stringify(options.body)}'`);
  }

  return parts.join(' ');
}

async function request<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;
  try {
    const res = await fetch(url, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...options.headers,
      },
    });

    if (!res.ok) {
      let detail = res.statusText;
      try {
        const errJson = await res.json();
        detail = errJson.detail || JSON.stringify(errJson);
      } catch {
        // use default statusText
      }
      throw new ApiError(res.status, `Request failed: ${res.status}`, detail);
    }

    return (await res.json()) as T;
  } catch (err: unknown) {
    if (err instanceof ApiError) throw err;
    if ((err as { name?: string })?.name === 'AbortError') {
      throw err; // pass through abort
    }
    throw new ApiError(
      0,
      'Backend unreachable',
      err instanceof Error ? err.message : 'Unknown network failure'
    );
  }
}

export const api = {
  async getHealth(signal?: AbortSignal, useMock: boolean = false): Promise<HealthResponse> {
    if (useMock) return MOCK_HEALTH;
    return request<HealthResponse>('/api/v1/health', { signal });
  },

  async searchChronos(
    req: SearchRequest,
    signal?: AbortSignal,
    useMock: boolean = false
  ): Promise<SearchResponse> {
    if (useMock) {
      await new Promise((r) => setTimeout(r, 60));
      return getMockChronosSearch(req.query, req.as_of, req.top_k || 5);
    }
    return request<SearchResponse>('/api/v1/search', {
      method: 'POST',
      body: JSON.stringify(req),
      signal,
    });
  },

  async searchBaseline(
    req: SearchRequest,
    signal?: AbortSignal,
    useMock: boolean = false
  ): Promise<SearchResponse> {
    if (useMock) {
      await new Promise((r) => setTimeout(r, 60));
      return getMockBaselineSearch(req.query, req.as_of, req.top_k || 5);
    }
    return request<SearchResponse>('/api/v1/search/baseline', {
      method: 'POST',
      body: JSON.stringify(req),
      signal,
    });
  },

  async getTimeline(
    clauseKey: string,
    signal?: AbortSignal,
    useMock: boolean = false
  ): Promise<TimelineResponse> {
    if (useMock) {
      await new Promise((r) => setTimeout(r, 50));
      return MOCK_TIMELINE;
    }
    const params = new URLSearchParams({ clause_key: clauseKey });
    return request<TimelineResponse>(`/api/v1/clauses/timeline?${params.toString()}`, { signal });
  },

  async getClausesAsOf(
    asOf: string,
    section: string,
    title: string = '01',
    path?: string,
    signal?: AbortSignal,
    useMock: boolean = false
  ): Promise<AsOfResponse> {
    if (useMock) {
      const hits = getMockChronosSearch('', asOf, 10).hits;
      return {
        as_of: asOf,
        title,
        section,
        count: hits.length,
        clauses: hits,
      };
    }
    const params = new URLSearchParams({ as_of: asOf, section, title });
    if (path) params.set('path', path);
    return request<AsOfResponse>(`/api/v1/clauses/as-of?${params.toString()}`, { signal });
  },

  async getBenchmark(
    signal?: AbortSignal,
    useMock: boolean = false
  ): Promise<BenchmarkResponse> {
    if (useMock) {
      await new Promise((r) => setTimeout(r, 50));
      return MOCK_BENCHMARK;
    }
    return request<BenchmarkResponse>('/api/v1/benchmark', { signal });
  },

  async askAnswer(
    req: AnswerRequest,
    signal?: AbortSignal,
    useMock: boolean = false
  ): Promise<AnswerResponse> {
    if (useMock) {
      await new Promise((r) => setTimeout(r, 400)); // simulate LLM latency
      return getMockAnswer(req.question, req.as_of, req.mode, req.top_k ?? 5);
    }
    return request<AnswerResponse>('/api/v1/answer', {
      method: 'POST',
      body: JSON.stringify(req),
      signal,
    });
  },

  async getLlmStatus(
    signal?: AbortSignal,
    useMock: boolean = false
  ): Promise<LLMStatusResponse> {
    if (useMock) return MOCK_LLM_STATUS;
    return request<LLMStatusResponse>('/api/v1/llm/status', { signal });
  },
};