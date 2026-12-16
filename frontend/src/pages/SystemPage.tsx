import React, { useState, useEffect } from 'react';
import {
  Server,
  Database,
  RefreshCw,
  AlertCircle,
  CheckCircle2,
  GitCommit,
  ShieldAlert,
  Calendar,
  Layers,
} from 'lucide-react';
import { PageTransition } from '../components/PageTransition';
import { PipelineDiagram } from '../components/PipelineDiagram';
import { api } from '../api/client';
import { HealthResponse } from '../api/types';
import { useChronosStore } from '../store/useChronosStore';

const TRANSITIONS = [
  {
    type: 'ADD',
    color: '#ffb000',
    meaning: 'Newly introduced regulatory clause without prior direct parent.',
  },
  {
    type: 'EXACT',
    color: '#ffb000',
    meaning: 'Verbatim re-promulgation or identical continuity across releases.',
  },
  {
    type: 'SUBSTANTIVE_EDIT',
    color: '#3fd0c9',
    meaning: 'Material alteration of legal meaning, obligations, or definitions.',
  },
  {
    type: 'COSMETIC',
    color: '#7a8599',
    meaning: 'Punctuation, formatting, or capitalization change without legal impact.',
  },
  {
    type: 'RENUMBER',
    color: '#818cf8',
    meaning: 'Clause text relocated to a different structural path or paragraph letter.',
  },
  {
    type: 'SPLIT',
    color: '#818cf8',
    meaning: 'A single clause bifurcated into two or more independent child rules.',
  },
  {
    type: 'MERGE',
    color: '#818cf8',
    meaning: 'Multiple previously distinct clauses unified into one single rule.',
  },
  {
    type: 'DELETE',
    color: '#ff5d3a',
    meaning: 'Clause revoked or stricken from the Code of Federal Regulations.',
  },
];

export const SystemPage: React.FC = () => {
  const { use_mock } = useChronosStore();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loadingHealth, setLoadingHealth] = useState(true);

  const checkHealth = () => {
    setLoadingHealth(true);
    api
      .getHealth(undefined, use_mock)
      .then((res) => {
        setHealth(res);
        setLoadingHealth(false);
      })
      .catch((err) => {
        setHealth({
          status: 'down',
          database: 'unreachable',
          clause_count: null,
          detail: err instanceof Error ? err.message : 'Connection refused',
        });
        setLoadingHealth(false);
      });
  };

  useEffect(() => {
    checkHealth();
  }, [use_mock]);

  const isUp = health?.status === 'ok' && health?.database.includes('up');

  return (
    <PageTransition>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 md:py-12 flex flex-col space-y-10">
        {/* Header */}
        <div className="flex flex-col space-y-2 border-b border-white/5 pb-6">
          <div className="flex items-center gap-2 text-xs font-mono text-amber">
            <Server className="w-4 h-4 text-amber" />
            <span className="uppercase tracking-wider">System Architecture</span>
          </div>
          <h1 className="font-serif text-3xl sm:text-5xl font-bold text-paper">
            System Design & Scope
          </h1>
          <p className="text-muted text-sm sm:text-base max-w-3xl">
            Live infrastructure status, end-to-end dataflow pipeline, bitemporal relational schema, and honest scope boundaries.
          </p>
        </div>

        {/* 1. Live Health Status Panel */}
        <div className="p-6 rounded-2xl bg-ink-900/60 border border-white/10 backdrop-blur-sm space-y-4">
          <div className="flex items-center justify-between border-b border-white/5 pb-3">
            <div className="flex items-center gap-2">
              <Database className="w-4 h-4 text-teal" />
              <h3 className="font-serif text-lg font-bold text-paper">
                Host Infrastructure & Health
              </h3>
            </div>
            <button
              onClick={checkHealth}
              disabled={loadingHealth}
              className="px-3 py-1 rounded bg-ink-950 border border-white/10 hover:border-amber/40 text-xs font-mono text-muted hover:text-paper transition-colors flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingHealth ? 'animate-spin text-amber' : ''}`} />
              <span>Refresh Status</span>
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 font-mono text-xs">
            {/* API Status */}
            <div className="p-4 rounded-xl bg-ink-950 border border-white/5 space-y-1">
              <span className="text-muted">FastAPI Service:</span>
              <div className="flex items-center gap-2 pt-1">
                {isUp ? (
                  <>
                    <CheckCircle2 className="w-4 h-4 text-teal" />
                    <span className="text-teal font-bold uppercase">Online ({health?.status})</span>
                  </>
                ) : (
                  <>
                    <AlertCircle className="w-4 h-4 text-ember" />
                    <span className="text-ember font-bold uppercase">Degraded / Offline</span>
                  </>
                )}
              </div>
            </div>

            {/* Database Container */}
            <div className="p-4 rounded-xl bg-ink-950 border border-white/5 space-y-1">
              <span className="text-muted">Postgres (pgvector:pg16):</span>
              <div className="flex items-center gap-2 pt-1">
                <span
                  className={`w-2.5 h-2.5 rounded-full ${
                    isUp ? 'bg-teal shadow-[0_0_8px_#3fd0c9]' : 'bg-ember'
                  }`}
                />
                <span className="text-paper font-semibold">{health?.database || 'down'}</span>
              </div>
            </div>

            {/* Clause Ingested Count */}
            <div className="p-4 rounded-xl bg-ink-950 border border-white/5 space-y-1">
              <span className="text-muted">Ingested Clauses:</span>
              <div className="font-serif text-2xl font-bold text-amber pt-0.5">
                {health?.clause_count !== null && health?.clause_count !== undefined
                  ? `${health.clause_count} rows`
                  : '—'}
              </div>
            </div>
          </div>

          {health?.detail && (
            <div className="p-3 rounded-lg bg-ink-950 text-xs font-mono text-muted border border-white/5">
              <span>Detail: {health.detail}</span>
            </div>
          )}
        </div>

        {/* 2. Animated SVG Pipeline Diagram */}
        <PipelineDiagram />

        {/* 3. Bitemporal Schema Panel + Worked Example */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Columns Definition */}
          <div className="p-6 rounded-2xl bg-ink-900/60 border border-white/10 backdrop-blur-sm space-y-4">
            <div className="flex items-center gap-2 border-b border-white/5 pb-3">
              <Layers className="w-4 h-4 text-amber" />
              <h3 className="font-serif text-lg font-bold text-paper">
                Bitemporal Clause Schema
              </h3>
            </div>
            <div className="space-y-3 font-mono text-xs">
              <div className="p-3 rounded-xl bg-ink-950 border border-white/5 space-y-1">
                <div className="flex justify-between">
                  <strong className="text-amber">valid_from</strong>
                  <span className="text-muted">timestamptz NOT NULL</span>
                </div>
                <p className="text-[11px] text-paper-dim font-sans">
                  Valid-time start: exact moment when the regulation legally took effect.
                </p>
              </div>

              <div className="p-3 rounded-xl bg-ink-950 border border-white/5 space-y-1">
                <div className="flex justify-between">
                  <strong className="text-amber">valid_to</strong>
                  <span className="text-muted">timestamptz NULL</span>
                </div>
                <p className="text-[11px] text-paper-dim font-sans">
                  Valid-time exclusive end point. <code className="text-teal">NULL</code> represents open-ended active law.
                </p>
              </div>

              <div className="p-3 rounded-xl bg-ink-950 border border-white/5 space-y-1">
                <div className="flex justify-between">
                  <strong className="text-teal">transaction_time</strong>
                  <span className="text-muted">timestamptz DEFAULT now()</span>
                </div>
                <p className="text-[11px] text-paper-dim font-sans">
                  System/audit time: exact timestamp when the record was ingested into PostgreSQL.
                </p>
              </div>

              <div className="p-3 rounded-xl bg-ink-950 border border-white/5 space-y-1">
                <div className="flex justify-between">
                  <strong className="text-paper">is_active</strong>
                  <span className="text-muted">boolean</span>
                </div>
                <p className="text-[11px] text-paper-dim font-sans">
                  Convenience index flag: <code className="text-teal">true</code> while valid_to IS NULL.
                </p>
              </div>
            </div>
          </div>

          {/* Half-Open Window Worked Example */}
          <div className="p-6 rounded-2xl bg-ink-900/60 border border-white/10 backdrop-blur-sm space-y-4">
            <div className="flex items-center gap-2 border-b border-white/5 pb-3">
              <Calendar className="w-4 h-4 text-teal" />
              <h3 className="font-serif text-lg font-bold text-paper">
                Worked Example: Half-Open Interval
              </h3>
            </div>
            <div className="p-4 rounded-xl bg-ink-950 border border-white/5 font-mono text-xs space-y-3">
              <div className="text-muted">
                Stored Clause Record:
                <div className="text-paper mt-1">
                  <code>valid_from = '2015-12-18'</code>, <code>valid_to = '2022-05-04'</code>
                </div>
              </div>

              <div className="border-t border-white/5 pt-2 space-y-2">
                <div className="flex items-start gap-2">
                  <span className="text-teal font-bold">Query 1:</span>
                  <div>
                    <code>as_of = '2018-06-01'</code>
                    <div className="text-teal text-[11px]">
                      ✔ MATCHES: 2015-12-18 &lt;= 2018-06-01 AND 2022-05-04 &gt; 2018-06-01
                    </div>
                  </div>
                </div>

                <div className="flex items-start gap-2">
                  <span className="text-ember font-bold">Query 2:</span>
                  <div>
                    <code>as_of = '2022-05-04'</code> (the exact release day)
                    <div className="text-ember text-[11px]">
                      ✘ EXPIRED: valid_to is exclusive. Superseded version took effect on 2022-05-04.
                    </div>
                  </div>
                </div>
              </div>

              <div className="p-2.5 rounded bg-ink-900 border border-white/5 text-[11px] text-muted leading-relaxed font-sans">
                <strong>Standard half-open interval rule:</strong> [valid_from, valid_to) prevents overlapping double-counting when regulations transition.
              </div>
            </div>
          </div>
        </div>

        {/* 4. Lineage Transition Taxonomy Legend */}
        <div className="p-6 rounded-2xl bg-ink-900/60 border border-white/10 backdrop-blur-sm space-y-4">
          <div className="flex items-center gap-2 border-b border-white/5 pb-3">
            <GitCommit className="w-4 h-4 text-amber" />
            <h3 className="font-serif text-lg font-bold text-paper">
              Lineage Transition Taxonomy
            </h3>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 font-mono text-xs">
            {TRANSITIONS.map((t) => (
              <div
                key={t.type}
                className="p-3.5 rounded-xl bg-ink-950 border border-white/5 space-y-1.5"
              >
                <div className="flex items-center gap-2">
                  <span
                    className="w-2.5 h-2.5 rounded-full"
                    style={{ backgroundColor: t.color }}
                  />
                  <strong style={{ color: t.color }}>{t.type}</strong>
                </div>
                <p className="text-[11px] text-paper-dim font-sans leading-snug">
                  {t.meaning}
                </p>
              </div>
            ))}
          </div>
        </div>

        {/* 5. Plain and Honest Scope & Limits Panel */}
        <div className="p-6 sm:p-8 rounded-2xl bg-ink-900/60 border border-amber/30 backdrop-blur-sm space-y-4">
          <div className="flex items-center gap-2 border-b border-white/5 pb-3">
            <ShieldAlert className="w-5 h-5 text-amber" />
            <h3 className="font-serif text-2xl font-bold text-paper">
              Scope & Honest Limitations
            </h3>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs font-mono text-paper-dim">
            <div className="p-4 rounded-xl bg-ink-950 border border-white/5 space-y-1">
              <strong className="text-amber">Retrieval Only (No LLM):</strong>
              <p className="font-sans text-muted">
                CHRONOS does not call any generative model (no Ollama, vLLM, OpenAI). It performs point-in-time filtered retrieval and outputs verifiable JSON.
              </p>
            </div>

            <div className="p-4 rounded-xl bg-ink-950 border border-white/5 space-y-1">
              <strong className="text-amber">No ANN Indexing:</strong>
              <p className="font-sans text-muted">
                Vector search uses exact cosine distance scan over pre-filtered candidate rows. No HNSW or IVFFlat index is configured on the Vector(384) column.
              </p>
            </div>

            <div className="p-4 rounded-xl bg-ink-950 border border-white/5 space-y-1">
              <strong className="text-amber">Single Postgres Container:</strong>
              <p className="font-sans text-muted">
                Only one docker container is run (<code className="text-teal">chronos-db</code>). The FastAPI API and ingest engine run directly on the host.
              </p>
            </div>

            <div className="p-4 rounded-xl bg-ink-950 border border-white/5 space-y-1">
              <strong className="text-amber">Corpus Scope:</strong>
              <p className="font-sans text-muted">
                Ingested and evaluated on CFR Title 01 § 12.1 historical release commits. No user authentication is implemented in this prototype.
              </p>
            </div>
          </div>
        </div>
      </div>
    </PageTransition>
  );
};
