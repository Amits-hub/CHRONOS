import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { AnimatePresence } from 'framer-motion';
import { Search, RefreshCw, AlertCircle, FileSearch, Sparkles, CheckCircle2 } from 'lucide-react';
import { useChronosStore, PRESET_QUERIES } from '../store/useChronosStore';
import { TimeScrubber } from '../components/TimeScrubber';
import { ClauseCard } from '../components/ClauseCard';
import { LeakageCounter } from '../components/LeakageCounter';
import { AnswerCard } from '../components/AnswerCard';
import { ProvenanceDrawer } from '../components/ProvenanceDrawer';
import { PageTransition } from '../components/PageTransition';
import { api, ApiError } from '../api/client';
import { ClauseOut } from '../api/types';
import { getTemporalTag } from '../utils/date';

export const ProofPage: React.FC = () => {
  const navigate = useNavigate();
  const {
    as_of,
    query,
    top_k,
    use_mock,
    setAsOf,
    setQuery,
    applyPreset,
    setSelectedClauseKey,
    setUseMock,
    setBackendHealthy,
  } = useChronosStore();

  const [searchInput, setSearchInput] = useState(query);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [baselineHits, setBaselineHits] = useState<ClauseOut[]>([]);
  const [chronosHits, setChronosHits] = useState<ClauseOut[]>([]);

  // Provenance Drawer State
  const [provenanceClause, setProvenanceClause] = useState<ClauseOut | null>(null);
  const [isProvenanceChronos, setIsProvenanceChronos] = useState<boolean>(true);

  const handleOpenProvenance = (clause: ClauseOut, isChronos: boolean) => {
    setProvenanceClause(clause);
    setIsProvenanceChronos(isChronos);
  };

  const handleViewTimeline = (clauseKey: string) => {
    setSelectedClauseKey(clauseKey);
    navigate(`/timeline?clause_key=${encodeURIComponent(clauseKey)}`);
  };

  const abortControllerRef = useRef<AbortController | null>(null);
  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Sync internal search input if query in store changes (e.g. from preset click)
  useEffect(() => {
    setSearchInput(query);
  }, [query]);

  // Execute dual searches
  const runSearch = useCallback(
    async (targetQuery: string, targetAsOf: string, mockMode: boolean) => {
      if (!targetQuery.trim()) return;

      // Abort previous in-flight requests
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
      abortControllerRef.current = new AbortController();
      const signal = abortControllerRef.current.signal;

      setLoading(true);
      setError(null);

      try {
        const [baselineRes, chronosRes] = await Promise.all([
          api.searchBaseline(
            {
              query: targetQuery,
              as_of: targetAsOf,
              top_k,
              title: '01',
              section: '12.1',
            },
            signal,
            mockMode
          ),
          api.searchChronos(
            {
              query: targetQuery,
              as_of: targetAsOf,
              top_k,
              title: '01',
              section: '12.1',
            },
            signal,
            mockMode
          ),
        ]);

        if (!signal.aborted) {
          setBaselineHits(baselineRes.hits || []);
          setChronosHits(chronosRes.hits || []);
          setLoading(false);
          if (!mockMode) {
            setBackendHealthy(true);
          }
        }
      } catch (err: unknown) {
        if (err instanceof Error && err.name === 'AbortError') {
          // ignore aborted requests
          return;
        }

        if (!signal.aborted) {
          setLoading(false);
          const msg = err instanceof ApiError ? err.detail : 'Failed to retrieve search results';
          setError(msg);

          if (!mockMode) {
            setBackendHealthy(false);
          }
        }
      }
    },
    [top_k, setBackendHealthy]
  );

  // Trigger debounced search on as_of or query or mock changes
  useEffect(() => {
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }

    debounceTimerRef.current = setTimeout(() => {
      runSearch(query, as_of, use_mock);
    }, 250);

    return () => {
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current);
      }
    };
  }, [query, as_of, use_mock, runSearch]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setQuery(searchInput);
  };

  // Compute leakage metrics client-side
  const baselineLeakedCount = baselineHits.filter((h) => {
    const tag = getTemporalTag(h.valid_from, h.valid_to, as_of);
    return tag === 'EXPIRED' || tag === 'FUTURE';
  }).length;

  const chronosLeakedCount = chronosHits.filter((h) => {
    const tag = getTemporalTag(h.valid_from, h.valid_to, as_of);
    return tag === 'EXPIRED' || tag === 'FUTURE';
  }).length;

  return (
    <PageTransition>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 md:py-12 flex flex-col space-y-10">
        {/* =================================================================== */}
        {/* HERO SECTION                                                       */}
        {/* =================================================================== */}
        <div className="flex flex-col items-center text-center space-y-5 pt-8 sm:pt-12">
          {/* Tagline Badge */}
          <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-ink-900 border border-white/10 text-xs font-mono text-muted shadow-sm">
            <span className="w-2 h-2 rounded-full bg-amber animate-pulse"></span>
            <span>Title 01 CFR § 12.1 Interactive Bitemporal Proof</span>
          </div>

          {/* Main Huge Headline */}
          <h1 className="font-serif text-[clamp(2.75rem,7vw,6.5rem)] font-bold tracking-tight text-paper leading-[1.05] max-w-5xl">
            Ask the law as it stood on <span className="text-amber underline decoration-amber decoration-[3px] underline-offset-8">any day</span>.
          </h1>

          {/* Subline */}
          <p className="font-sans text-sm sm:text-base md:text-lg text-muted max-w-2xl font-normal leading-relaxed">
            Bitemporal retrieval over versioned federal regulations. Deterministic. Auditable.
          </p>
        </div>

        {/* =================================================================== */}
        {/* TIME SCRUBBER (THE CENTREPIECE)                                    */}
        {/* =================================================================== */}
        <div className="w-full bg-ink-900/70 border border-white/10 rounded-2xl p-6 sm:p-8 backdrop-blur-md shadow-2xl relative overflow-hidden">
          {/* Subtle amber radial background glow */}
          <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-3/4 h-24 bg-amber/10 blur-3xl pointer-events-none" />

          <TimeScrubber asOf={as_of} onDateChange={setAsOf} />
        </div>

        {/* =================================================================== */}
        {/* SEARCH & PRESETS                                                   */}
        {/* =================================================================== */}
        <div className="w-full flex flex-col space-y-4">
          <form onSubmit={handleSearchSubmit} className="w-full flex gap-2">
            <div className="relative flex-1">
              <Search className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-muted" />
              <input
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search regulations (e.g. daily Federal Register paper microfiche copies)..."
                className="w-full pl-10 pr-4 py-3 rounded-xl bg-ink-900 border border-white/10 text-paper font-mono text-sm placeholder:text-muted/60 focus:outline-none focus:border-amber/60 focus:ring-1 focus:ring-amber/40 transition-colors shadow-inner"
              />
            </div>
            <button
              type="submit"
              className="px-5 py-3 rounded-xl bg-amber text-ink-950 font-sans font-semibold text-sm hover:bg-amber/90 transition-colors flex items-center gap-2 shadow-lg shadow-amber/10"
            >
              <span>Search</span>
            </button>
          </form>

          {/* Preset Chips */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-mono text-muted mr-1">Presets:</span>
            {PRESET_QUERIES.map((p) => {
              const isSelected = query === p.query && as_of === p.as_of;
              return (
                <button
                  key={p.id}
                  onClick={() => applyPreset(p)}
                  className={`text-xs px-3 py-1.5 rounded-lg border font-mono transition-all flex items-center gap-1.5 ${
                    isSelected
                      ? 'bg-amber/20 border-amber text-amber font-medium shadow-[0_0_10px_rgba(255,176,0,0.15)]'
                      : 'bg-ink-900 border-white/10 text-paper-dim hover:border-white/30 hover:text-paper'
                  }`}
                >
                  <Sparkles className="w-3 h-3 text-amber/80" />
                  <span>{p.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* =================================================================== */}
        {/* SPLIT-SCREEN PROOF COLUMNS                                         */}
        {/* =================================================================== */}
        <div className="w-full space-y-4">
          {/* Error Banner with Retry */}
          {error && (
            <div className="p-4 rounded-xl bg-ember/15 border border-ember/30 text-ember flex items-center justify-between gap-4">
              <div className="flex items-center gap-2">
                <AlertCircle className="w-5 h-5 flex-shrink-0" />
                <span className="text-xs sm:text-sm font-mono">{error}</span>
              </div>
              <div className="flex items-center gap-2">
                {!use_mock && (
                  <button
                    onClick={() => setUseMock(true)}
                    className="px-3 py-1 bg-amber text-ink-950 rounded text-xs font-medium hover:bg-amber/90 transition-colors"
                  >
                    Switch to Mock Mode
                  </button>
                )}
                <button
                  onClick={() => runSearch(query, as_of, use_mock)}
                  className="px-3 py-1 bg-ink-800 text-paper rounded text-xs font-medium hover:bg-ink-700 transition-colors flex items-center gap-1"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>Retry</span>
                </button>
              </div>
            </div>
          )}

          {/* Two-Column Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
            {/* --------------------------------------------------------------- */}
            {/* LEFT COLUMN: STANDARD RAG (BASELINE)                            */}
            {/* --------------------------------------------------------------- */}
            <div className="flex flex-col space-y-4 bg-ink-900/40 border border-white/5 rounded-2xl p-5 sm:p-6 backdrop-blur-sm">
              <div className="flex flex-col space-y-2 border-b border-white/5 pb-4">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs text-muted uppercase tracking-wider">
                    Standard RAG
                  </span>
                  <span className="text-[11px] font-mono text-muted/70">
                    Endpoint: <code className="text-muted">/search/baseline</code>
                  </span>
                </div>
                <h2 className="font-serif text-xl sm:text-2xl font-bold text-paper">
                  Non-Temporal Retrieval
                </h2>
                <p className="text-xs text-muted">
                  Vector/keyword match over all versions without validity predicate. Prone to time-leakage.
                </p>

                {/* Leakage Counter on Left */}
                <div className="pt-2">
                  <LeakageCounter
                    leakedCount={baselineLeakedCount}
                    totalHits={baselineHits.length}
                    isChronos={false}
                  />
                </div>
              </div>

              {/* Hit List / Skeletons / Empty State */}
              <div className="flex flex-col space-y-4 min-h-[300px]">
                {loading ? (
                  Array.from({ length: 3 }).map((_, i) => (
                    <div
                      key={i}
                      className="rounded-lg p-5 bg-ink-800/60 border border-white/5 animate-pulse space-y-3"
                    >
                      <div className="h-4 bg-white/10 rounded w-1/3" />
                      <div className="h-3 bg-white/10 rounded w-full" />
                      <div className="h-3 bg-white/10 rounded w-5/6" />
                      <div className="h-3 bg-white/10 rounded w-1/2 pt-2" />
                    </div>
                  ))
                ) : baselineHits.length === 0 ? (
                  <div className="flex-1 flex flex-col items-center justify-center p-8 text-center text-muted border border-dashed border-white/10 rounded-xl space-y-2">
                    <FileSearch className="w-8 h-8 opacity-40 text-muted" />
                    <span className="text-sm font-serif">No clauses found for this query</span>
                  </div>
                ) : (
                  <AnimatePresence mode="popLayout">
                    {baselineHits.map((h) => (
                      <ClauseCard
                        key={h.id}
                        clause={h}
                        asOf={as_of}
                        isChronosColumn={false}
                        onOpenProvenance={handleOpenProvenance}
                        onViewTimeline={handleViewTimeline}
                      />
                    ))}
                  </AnimatePresence>
                )}
              </div>
            </div>

            {/* --------------------------------------------------------------- */}
            {/* RIGHT COLUMN: CHRONOS BITEMPORAL                                */}
            {/* --------------------------------------------------------------- */}
            <div className="flex flex-col space-y-4 bg-ink-900/40 border border-amber/20 rounded-2xl p-5 sm:p-6 backdrop-blur-sm relative shadow-[0_0_30px_rgba(255,176,0,0.04)] lg:sticky lg:top-24">
              {/* Highlight Glow Border */}
              <div className="absolute top-0 right-0 left-0 h-1 bg-gradient-to-r from-transparent via-amber to-transparent rounded-t-2xl" />

              <div className="flex flex-col space-y-2 border-b border-white/5 pb-4">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs text-amber uppercase tracking-wider flex items-center gap-1.5 font-semibold">
                    <CheckCircle2 className="w-3.5 h-3.5 text-amber" />
                    CHRONOS Engine
                  </span>
                  <span className="text-[11px] font-mono text-muted/70">
                    Endpoint: <code className="text-amber/80">/search</code>
                  </span>
                </div>
                <h2 className="font-serif text-xl sm:text-2xl font-bold text-amber">
                  Bitemporal Pre-Filtered Retrieval
                </h2>
                <p className="text-xs text-muted">
                  Strict legal validity filter applied <em>before</em> distance ranking: <code className="text-amber/90 font-mono text-[11px]">valid_from &lt;= as_of &lt; valid_to</code>.
                </p>

                {/* Counter on Right */}
                <div className="pt-2">
                  <LeakageCounter
                    leakedCount={chronosLeakedCount}
                    totalHits={chronosHits.length}
                    isChronos={true}
                  />
                </div>
              </div>

              {/* Hit List / Skeletons / Empty State */}
              <div className="flex flex-col space-y-4 min-h-[300px]">
                {loading ? (
                  Array.from({ length: 3 }).map((_, i) => (
                    <div
                      key={i}
                      className="rounded-lg p-5 bg-ink-800/60 border border-amber/10 animate-pulse space-y-3"
                    >
                      <div className="h-4 bg-amber/10 rounded w-1/3" />
                      <div className="h-3 bg-white/10 rounded w-full" />
                      <div className="h-3 bg-white/10 rounded w-5/6" />
                      <div className="h-3 bg-white/10 rounded w-1/2 pt-2" />
                    </div>
                  ))
                ) : chronosHits.length === 0 ? (
                  <div className="flex-1 flex flex-col items-center justify-center p-8 text-center text-muted border border-dashed border-amber/20 rounded-xl space-y-2">
                    <FileSearch className="w-8 h-8 opacity-40 text-amber" />
                    <span className="text-sm font-serif text-paper">
                      No clause was in force on this date
                    </span>
                    <span className="text-xs text-muted">
                      Try scrubbing to another date or selecting a preset
                    </span>
                  </div>
                ) : (
                  <AnimatePresence mode="popLayout">
                    {chronosHits.map((h) => (
                      <ClauseCard
                        key={h.id}
                        clause={h}
                        asOf={as_of}
                        isChronosColumn={true}
                        onOpenProvenance={handleOpenProvenance}
                        onViewTimeline={handleViewTimeline}
                      />
                    ))}
                  </AnimatePresence>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* =================================================================== */}
        {/* M3: GROUNDED ANSWER LAYER                                           */}
        {/* =================================================================== */}
        <AnswerCard />

        {/* Audit & Provenance Drawer */}
        <ProvenanceDrawer
          isOpen={!!provenanceClause}
          onClose={() => setProvenanceClause(null)}
          clause={provenanceClause}
          asOf={as_of}
          isChronosColumn={isProvenanceChronos}
        />
      </div>
    </PageTransition>
  );
};