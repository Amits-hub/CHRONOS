import { create } from 'zustand';
import type { AnswerMode } from '../api/types';

export interface PresetQuery {
  id: string;
  label: string;
  query: string;
  as_of: string;
}

export const PRESET_QUERIES: PresetQuery[] = [
  {
    id: 'paper-microfiche',
    label: 'Paper/microfiche @ 2018-06-01',
    query: 'Are paper or microfiche copies of the Federal Register available?',
    as_of: '2018-06-01',
  },
  {
    id: 'subscription-expiry-pre',
    label: 'Future-only text @ 2020-03-01 (LEAK)',
    query: 'What happens to subscription requests at year end?',
    as_of: '2020-03-01',
  },
  {
    id: 'subscription-expiry-post',
    label: 'Subscription expiry @ 2023-06-01',
    query: 'What happens to subscription requests at year end?',
    as_of: '2023-06-01',
  },
  {
    id: 'congress-pre',
    label: 'Members of Congress @ 2019-01-15',
    query: 'How do Members of Congress receive copies of the daily Federal Register?',
    as_of: '2019-01-15',
  },
  {
    id: 'online-availability-pre',
    label: 'Online-only text @ 2018-06-01 (LEAK)',
    query: 'How is the Federal Register officially maintained and made available online?',
    as_of: '2018-06-01',
  },
  {
    id: 'executive-agencies-pre',
    label: 'Executive agencies @ 2019-06-01',
    query: 'How are executive agencies allocated copies of the Federal Register?',
    as_of: '2019-06-01',
  },
  {
    id: 'extra-copies-pre',
    label: 'Extra copies for agency use @ 2019-06-01',
    query: 'Can an agency order extra copies of a Federal Register issue?',
    as_of: '2019-06-01',
  },
];

interface ChronosState {
  as_of: string;
  query: string;
  top_k: number;
  selected_clause_key: string;
  use_mock: boolean;
  backend_healthy: boolean | null;
  server_clause_count: number | null;
  answer_mode: AnswerMode;

  setAnswerMode: (mode: AnswerMode) => void;
  setAsOf: (asOf: string) => void;
  setQuery: (query: string) => void;
  setTopK: (topK: number) => void;
  setSelectedClauseKey: (key: string) => void;
  setUseMock: (useMock: boolean) => void;
  setBackendHealthy: (healthy: boolean, count?: number | null) => void;
  applyPreset: (preset: PresetQuery) => void;
  syncFromUrl: (searchParams: URLSearchParams) => void;
  getUrlSearchParams: () => URLSearchParams;
}

// Initial values from URL if present
const getInitialFromUrl = () => {
  if (typeof window === 'undefined') {
    return {
      as_of: '2018-06-01',
      query: PRESET_QUERIES[0].query,
      top_k: 5,
      clause_key: '01:12.1:a::1',
      use_mock: import.meta.env.VITE_USE_MOCK === 'true',
      answer_mode: 'chronos' as AnswerMode,
    };
  }

  const params = new URLSearchParams(window.location.search);
  const modeParam = params.get('answer_mode');
  return {
    as_of: params.get('as_of') || '2018-06-01',
    query: params.get('query') || PRESET_QUERIES[0].query,
    top_k: params.get('top_k') ? parseInt(params.get('top_k')!, 10) : 5,
    clause_key: params.get('clause_key') || '01:12.1:a::1',
    use_mock: params.get('mock') === 'true' || import.meta.env.VITE_USE_MOCK === 'true',
    answer_mode:
      modeParam === 'unfiltered_prompted' ? 'unfiltered_prompted' : ('chronos' as AnswerMode),
  };
};

const initial = getInitialFromUrl();

export const useChronosStore = create<ChronosState>((set, get) => ({
  as_of: initial.as_of,
  query: initial.query,
  top_k: initial.top_k,
  selected_clause_key: initial.clause_key,
  use_mock: initial.use_mock,
  answer_mode: initial.answer_mode,
  backend_healthy: null,
  server_clause_count: null,

  setAsOf: (as_of) => {
    set({ as_of });
    syncStateToUrl({ as_of });
  },

  setQuery: (query) => {
    set({ query });
    syncStateToUrl({ query });
  },

  setTopK: (top_k) => {
    set({ top_k });
    syncStateToUrl({ top_k });
  },

  setSelectedClauseKey: (selected_clause_key) => {
    set({ selected_clause_key });
    syncStateToUrl({ clause_key: selected_clause_key });
  },

  setUseMock: (use_mock) => {
    set({ use_mock });
    syncStateToUrl({ mock: use_mock ? 'true' : 'false' });
  },

  setAnswerMode: (answer_mode) => {
    set({ answer_mode });
    syncStateToUrl({ answer_mode });
  },

  setBackendHealthy: (backend_healthy, count) => {
    set({
      backend_healthy,
      server_clause_count: count !== undefined ? count : get().server_clause_count,
    });
  },

  applyPreset: (preset) => {
    set({
      as_of: preset.as_of,
      query: preset.query,
    });
    syncStateToUrl({
      as_of: preset.as_of,
      query: preset.query,
    });
  },

  syncFromUrl: (searchParams) => {
    const as_of = searchParams.get('as_of');
    const query = searchParams.get('query');
    const top_k = searchParams.get('top_k');
    const clause_key = searchParams.get('clause_key');
    const mock = searchParams.get('mock');

    set((state) => ({
      as_of: as_of || state.as_of,
      query: query || state.query,
      top_k: top_k ? parseInt(top_k, 10) : state.top_k,
      selected_clause_key: clause_key || state.selected_clause_key,
      use_mock: mock !== null ? mock === 'true' : state.use_mock,
    }));
  },

  getUrlSearchParams: () => {
    const state = get();
    const params = new URLSearchParams();
    params.set('as_of', state.as_of);
    params.set('query', state.query);
    params.set('top_k', state.top_k.toString());
    params.set('clause_key', state.selected_clause_key);
    if (state.use_mock) params.set('mock', 'true');
    return params;
  },
}));

function syncStateToUrl(updates: Record<string, string | number>) {
  if (typeof window === 'undefined') return;
  const url = new URL(window.location.href);
  Object.entries(updates).forEach(([k, v]) => {
    url.searchParams.set(k, String(v));
  });
  window.history.replaceState({}, '', url.toString());
}