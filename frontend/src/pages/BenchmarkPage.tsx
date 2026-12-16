import React, { useEffect, useState, useMemo } from 'react';
import { Copy, Check, BarChart3, AlertCircle, RefreshCw, Sparkles, Terminal, FileCode2 } from 'lucide-react';
import { PageTransition } from '../components/PageTransition';
import { BenchmarkChart } from '../components/BenchmarkChart';
import { api, ApiError } from '../api/client';
import { BenchmarkResponse } from '../api/types';
import { MOCK_BENCHMARK } from '../mock/fixtures';
import { useChronosStore } from '../store/useChronosStore';

export const BenchmarkPage: React.FC = () => {
  const { use_mock } = useChronosStore();
  const [data, setData] = useState<BenchmarkResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [is404, setIs404] = useState(false);
  const [copied, setCopied] = useState(false);

  const fetchBenchmark = (mockMode: boolean) => {
    setLoading(true);
    setError(null);
    setIs404(false);

    api
      .getBenchmark(undefined, mockMode)
      .then((res) => {
        setData(res);
        setLoading(false);
      })
      .catch((err) => {
        setLoading(false);
        if (err instanceof ApiError && err.status === 404) {
          setIs404(true);
          setError(err.detail);
        } else {
          setError(err instanceof Error ? err.message : 'Failed to load benchmark results');
        }
      });
  };

  useEffect(() => {
    fetchBenchmark(use_mock);
  }, [use_mock]);

  // Dynamically discover methods from data.methods, data.summary, or case results
  const methods = useMemo(() => {
    if (!data) return [];
    const detected = new Set<string>();

    if (data.methods) {
      Object.keys(data.methods).forEach((k) => detected.add(k));
    }
    if (data.summary) {
      Object.keys(data.summary).forEach((key) => {
        const match = key.match(/^([a-zA-Z0-9_]+)_avg_/);
        if (match) detected.add(match[1]);
      });
    }
    if (data.cases && data.cases.length > 0) {
      if (data.cases[0].results) {
        Object.keys(data.cases[0].results).forEach((k) => detected.add(k));
      }
      Object.keys(data.cases[0]).forEach((key) => {
        const match = key.match(/^([a-zA-Z0-9_]+)_(hallucination_rate|leakage_rate|precision_at_k)/);
        if (match) detected.add(match[1]);
      });
    }

    const order = Array.from(detected);
    // Put chronos first if present
    order.sort((a, b) => {
      if (a === 'chronos') return -1;
      if (b === 'chronos') return 1;
      return a.localeCompare(b);
    });

    const paletteMap: Record<string, string> = {
      chronos: '#ffb000',
      standard: '#7a8599',
      post_filter: '#3fd0c9',
      soft_rerank: '#818cf8',
    };
    const fallbackColors = ['#ff5d3a', '#eab308', '#ec4899', '#6366f1'];

    return order.map((m, idx) => ({
      id: m,
      label: m === 'chronos' ? 'CHRONOS' : m.replace(/_/g, ' ').toUpperCase(),
      color: paletteMap[m] || fallbackColors[idx % fallbackColors.length],
    }));
  }, [data]);

  const formatRaw = (val: unknown): string => {
    if (val === null || val === undefined) return 'n/a';
    return String(val);
  };

  const METRIC_FORMATTERS: Record<string, (v: number) => string> = {
    leakage_rate: (v) => `${(v * 100).toFixed(2)}%`,
    hallucination_rate: (v) => `${(v * 100).toFixed(2)}%`,
    wrong_era_rate: (v) => `${(v * 100).toFixed(2)}%`,
    hit_at_k: (v) => v.toFixed(3),
    reciprocal_rank: (v) => v.toFixed(3),
    key_precision_at_k: (v) => v.toFixed(3),
    latency_ms: (v) => v.toFixed(2),
  };

  const formatMetric = (metricId: string, val: unknown): string => {
    if (val === null || val === undefined) return 'n/a';
    if (typeof val !== 'number' || !Number.isFinite(val)) return String(val);
    const fmt = METRIC_FORMATTERS[metricId];
    return fmt ? fmt(val) : String(val);
  };

  const getMethodAvg = (methodId: string, metric: string): unknown => {
    if (!data) return 'n/a';
    if (data.methods && data.methods[methodId]) {
      return data.methods[methodId][`avg_${metric}`];
    }
    if (data.summary) {
      const flat = data.summary[`${methodId}_avg_${metric}`];
      if (flat !== undefined) return flat;
      if (metric === 'leakage_rate') {
        return data.summary[`${methodId}_avg_hallucination_rate`];
      }
    }
    return undefined;
  };

  const reproduceCommand = `python -m scripts.ingest_title --title 01 --section 12.1\npython -m eval.benchmark --top-k 5 --out eval/eval_results.json`;

  const handleCopyCommand = () => {
    navigator.clipboard.writeText(reproduceCommand);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <PageTransition>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 md:py-12 flex flex-col space-y-10">
        {/* Header */}
        <div className="flex flex-col space-y-2 border-b border-white/5 pb-6">
          <div className="flex items-center gap-2 text-xs font-mono text-amber">
            <BarChart3 className="w-4 h-4 text-amber" />
            <span className="uppercase tracking-wider">Retrieval Evaluation</span>
          </div>
          <h1 className="font-serif text-3xl sm:text-5xl font-bold text-paper">
            Benchmark: Temporal vs Standard RAG
          </h1>
          <p className="text-muted text-sm sm:text-base max-w-3xl">
            Empirical comparison between CHRONOS (bitemporal point-in-time filtered) and alternative retrieval baselines over historical eCFR test cases.
          </p>
        </div>

        {/* Loading state */}
        {loading ? (
          <div className="w-full h-80 rounded-2xl bg-ink-900/60 border border-white/5 animate-pulse flex items-center justify-center font-mono text-sm text-muted">
            Loading benchmark dataset & evaluation metrics...
          </div>
        ) : is404 ? (
          /* 404 Empty State with instructions */
          <div className="rounded-2xl border border-white/10 bg-ink-900/60 p-8 sm:p-12 text-center space-y-6 max-w-2xl mx-auto backdrop-blur-sm">
            <AlertCircle className="w-12 h-12 text-amber mx-auto opacity-80" />
            <div className="space-y-2">
              <h2 className="font-serif text-2xl font-bold text-paper">
                Benchmark Results Not Generated Yet
              </h2>
              <p className="text-sm text-muted font-sans">
                {error || 'eval/eval_results.json was not found on the server.'}
              </p>
            </div>

            {/* Reproduction commands */}
            <div className="bg-ink-950 p-4 rounded-xl border border-white/10 text-left space-y-2">
              <div className="flex items-center justify-between text-xs font-mono text-muted">
                <span>Run command in repository root:</span>
                <button
                  onClick={handleCopyCommand}
                  className="flex items-center gap-1 text-amber hover:underline"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-teal" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </button>
              </div>
              <pre className="font-mono text-xs text-amber leading-relaxed overflow-x-auto p-2 bg-ink-900/80 rounded">
                {reproduceCommand}
              </pre>
            </div>

            <div className="pt-2 flex flex-wrap justify-center gap-3">
              <button
                onClick={() => {
                  setData(MOCK_BENCHMARK);
                  setIs404(false);
                }}
                className="px-4 py-2.5 rounded-xl bg-amber text-ink-950 font-semibold text-xs font-mono hover:bg-amber/90 transition-colors flex items-center gap-2"
              >
                <Sparkles className="w-4 h-4" />
                <span>Load Mock Results (MOCK)</span>
              </button>
              <button
                onClick={() => fetchBenchmark(use_mock)}
                className="px-4 py-2.5 rounded-xl bg-ink-800 text-paper font-semibold text-xs font-mono hover:bg-ink-700 transition-colors flex items-center gap-1.5"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Check Again</span>
              </button>
            </div>
          </div>
        ) : error ? (
          /* General Error State */
          <div className="p-6 rounded-2xl bg-ember/15 border border-ember/30 text-ember flex items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <AlertCircle className="w-6 h-6 flex-shrink-0" />
              <span className="font-mono text-sm">{error}</span>
            </div>
            <button
              onClick={() => fetchBenchmark(use_mock)}
              className="px-4 py-2 bg-ink-800 text-paper rounded-lg text-xs font-medium hover:bg-ink-700 transition-colors"
            >
              Retry
            </button>
          </div>
        ) : data ? (
          /* Real Benchmark Content */
          <div className="space-y-10">
            {/* 1. Summary Headline Metrics Strip across all discovered methods */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4">
              {[
                { id: 'leakage_rate', label: 'Leakage Rate (Target 0)', highlight: true },
                { id: 'hit_at_k', label: 'Hit@k (Target 1.0)' },
                { id: 'reciprocal_rank', label: 'MRR (Reciprocal Rank)' },
                { id: 'wrong_era_rate', label: 'Wrong-Era Exposure' },
                { id: 'latency_ms', label: 'Latency (avg ms)' },
              ].map((metric) => (
                <div
                  key={metric.id}
                  className={`p-5 rounded-2xl bg-ink-900/70 border space-y-2 shadow-lg ${
                    metric.highlight ? 'border-amber/30 relative overflow-hidden' : 'border-white/10'
                  }`}
                >
                  <span
                    className={`text-[11px] font-mono uppercase tracking-wider font-semibold ${
                      metric.highlight ? 'text-amber' : 'text-paper'
                    }`}
                  >
                    {metric.label}
                  </span>
                  <div
                    className={`font-serif text-3xl sm:text-4xl font-bold ${
                      metric.highlight
                        ? 'text-amber drop-shadow-[0_0_10px_rgba(255,176,0,0.3)]'
                        : 'text-paper'
                    }`}
                  >
                    {formatMetric(metric.id, getMethodAvg('chronos', metric.id))}
                  </div>
                  <div className="pt-2 border-t border-white/5 space-y-1 text-[11px] font-mono">
                    {methods
                      .filter((m) => m.id !== 'chronos')
                      .map((m) => (
                        <div key={m.id} className="flex justify-between items-center text-muted">
                          <span>{m.label}:</span>
                          <span className="text-paper-dim font-medium">
                            {formatMetric(metric.id, getMethodAvg(m.id, metric.id))}
                          </span>
                        </div>
                      ))}
                  </div>
                </div>
              ))}
            </div>

            {/* Evaluation Scope Note */}
            <div className="p-4 rounded-xl bg-ink-900/80 border border-white/5 flex flex-wrap items-center justify-between gap-3 text-xs font-mono text-muted">
              <div>
                <strong className="text-paper">Evaluation Scope:</strong> Pilot evaluation over{' '}
                <strong className="text-amber">{data.case_count} cases</strong> | Mode:{' '}
                <strong className="text-paper">{data.mode || 'keyword'}</strong> | Embedder:{' '}
                <strong className="text-paper">{data.embedder || 'HashingEmbeddingProvider'}</strong> | CFR Title 01 § 12.1 | k = {data.top_k || 5}.
              </div>
              {data.generated_at && (
                <div className="text-[11px] text-muted/80">
                  Generated: {data.generated_at}
                </div>
              )}
            </div>

            {/* 2. Hand-Built SVG Grouped Bar Charts */}
            <div className="space-y-6">
              <BenchmarkChart
                title="Temporal Hallucination / Leakage Rate"
                subtitle="Fraction of top-k retrieved clauses invalid on query as_of date (CHRONOS target: 0%)"
                metricKeyPart="leakage_rate"
                cases={data.cases}
                methodsSummary={data.methods}
                summary={data.summary as Record<string, unknown>}
                methods={methods}
              />

              <BenchmarkChart
                title="Reciprocal Rank / Hit Metric by Case"
                subtitle="Search reciprocal rank across evaluated point-in-time regulatory queries"
                metricKeyPart="reciprocal_rank"
                cases={data.cases}
                methodsSummary={data.methods}
                summary={data.summary as Record<string, unknown>}
                methods={methods}
              />
            </div>

            {/* 3. Per-Case Results Table */}
            <div className="w-full bg-ink-900/60 border border-white/10 rounded-2xl p-6 backdrop-blur-sm space-y-4">
              <div className="flex items-center justify-between border-b border-white/5 pb-3">
                <div>
                  <h3 className="font-serif text-xl font-bold text-paper">Per-Case Benchmark Details</h3>
                  <p className="text-xs text-muted">Direct output numbers from evaluation runner across methods</p>
                </div>
                <span className="text-xs font-mono text-muted">{data.cases.length} cases evaluated</span>
              </div>

              <div className="w-full overflow-x-auto">
                <table className="w-full text-left font-mono text-xs text-paper-dim border-collapse">
                  <thead>
                    <tr className="border-b border-white/10 text-muted uppercase text-[11px]">
                      <th className="py-2.5 px-3">Case ID</th>
                      <th className="py-2.5 px-3">As Of</th>
                      <th className="py-2.5 px-3">Query</th>
                      {methods.map((m) => (
                        <th
                          key={m.id}
                          className={`py-2.5 px-3 text-center ${m.id === 'chronos' ? 'text-amber' : 'text-muted'}`}
                        >
                          {m.label} Leakage
                        </th>
                      ))}
                      {methods.map((m) => (
                        <th key={`hits_${m.id}`} className="py-2.5 px-3 text-center text-muted">
                          {m.label} Hits
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {data.cases.map((c) => (
                      <tr key={c.case_id} className="hover:bg-white/[0.02] transition-colors">
                        <td className="py-2.5 px-3 font-semibold text-paper whitespace-nowrap">
                          {c.case_id}
                        </td>
                        <td className="py-2.5 px-3 text-amber whitespace-nowrap">{c.as_of}</td>
                        <td className="py-2.5 px-3 max-w-xs truncate text-paper font-sans text-xs">
                          {c.query}
                        </td>
                        {methods.map((m) => {
                          const res = c.results?.[m.id];
                          const leakVal = res?.leakage_rate ?? c[`${m.id}_leakage_rate`] ?? c[`${m.id}_hallucination_rate`];
                          return (
                            <td
                              key={m.id}
                              className={`py-2.5 px-3 text-center font-bold ${
                                m.id === 'chronos'
                                  ? 'text-amber'
                                  : leakVal === 0
                                  ? 'text-teal'
                                  : 'text-ember'
                              }`}
                            >
                              {formatMetric('leakage_rate', leakVal)}
                            </td>
                          );
                        })}
                        {methods.map((m) => {
                          const res = c.results?.[m.id];
                          const hitVal = res?.hits ?? c[`${m.id}_hits`];
                          return (
                            <td key={`hits_${m.id}`} className="py-2.5 px-3 text-center text-muted">
                              {formatRaw(hitVal)}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* 4. Reproduction & Metadata Panel */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* How to reproduce */}
              <div className="bg-ink-900/60 border border-white/10 rounded-2xl p-6 backdrop-blur-sm space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-xs font-mono text-amber">
                    <Terminal className="w-4 h-4" />
                    <span className="uppercase font-semibold tracking-wider">How to Reproduce</span>
                  </div>
                  <button
                    onClick={handleCopyCommand}
                    className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-ink-950 border border-white/10 text-xs font-mono text-muted hover:text-paper hover:border-amber/40 transition-colors"
                  >
                    {copied ? <Check className="w-3.5 h-3.5 text-teal" /> : <Copy className="w-3.5 h-3.5" />}
                    <span>{copied ? 'Copied' : 'Copy command'}</span>
                  </button>
                </div>
                <pre className="p-3.5 rounded-xl bg-ink-950 font-mono text-xs text-amber leading-relaxed overflow-x-auto border border-white/5 shadow-inner">
                  {reproduceCommand}
                </pre>
              </div>

              {/* Dataset Metadata */}
              <div className="bg-ink-900/60 border border-white/10 rounded-2xl p-6 backdrop-blur-sm space-y-3">
                <div className="flex items-center gap-2 text-xs font-mono text-teal">
                  <FileCode2 className="w-4 h-4" />
                  <span className="uppercase font-semibold tracking-wider">Evaluation Dataset Metadata</span>
                </div>
                <div className="p-3.5 rounded-xl bg-ink-950 font-mono text-xs text-muted space-y-2 border border-white/5">
                  <div className="flex justify-between">
                    <span>Corpus Scope:</span>
                    <strong className="text-paper">CFR Title 01 § 12.1</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Retrieval Mode:</span>
                    <strong className="text-paper">{data.mode || 'keyword'}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Embedding Model:</span>
                    <strong className="text-paper">{data.embedder || 'HashingEmbeddingProvider'}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Case Count:</span>
                    <strong className="text-amber">{data.case_count} cases</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Top-k depth:</span>
                    <strong className="text-paper">{data.top_k || 5}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Artifact output:</span>
                    <code className="text-paper text-[11px]">eval/eval_results.json</code>
                  </div>
                </div>
              </div>
            </div>

            {/* 5. Honest Footnote */}
            <div className="p-4 rounded-xl border border-white/5 bg-ink-950/70 text-xs font-mono text-muted/90 leading-relaxed">
              <strong>Honest Footnote:</strong> CHRONOS applies the validity predicate{' '}
              <code className="text-amber">valid_from &lt;= as_of &lt; valid_to</code> before ranking, so zero leakage is guaranteed by construction. The comparison measures how much a non-temporal retriever leaks. Results cover Title 01 Sec 12.1 only across {data.case_count} benchmark cases.
            </div>
          </div>
        ) : null}
      </div>
    </PageTransition>
  );
};