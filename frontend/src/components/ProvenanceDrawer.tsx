import React, { useEffect, useState, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Check, Copy, ShieldCheck, AlertOctagon, Clock, Database, GitCommit } from 'lucide-react';
import { ClauseOut, TimelineResponse } from '../api/types';
import { api, buildCurlCommand } from '../api/client';
import { formatDateISO, formatDateHuman, getTemporalTag } from '../utils/date';
import { useChronosStore } from '../store/useChronosStore';

// In-memory cache for timeline fetches
const timelineCache = new Map<string, TimelineResponse>();

interface ProvenanceDrawerProps {
  clause: ClauseOut | null;
  isOpen: boolean;
  onClose: () => void;
  asOf: string;
  isChronosColumn?: boolean;
}

export const ProvenanceDrawer: React.FC<ProvenanceDrawerProps> = ({
  clause,
  isOpen,
  onClose,
  asOf,
  isChronosColumn = false,
}) => {
  const { query, top_k, use_mock } = useChronosStore();
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null);
  const [loadingLineage, setLoadingLineage] = useState(false);
  const [copied, setCopied] = useState(false);
  const drawerRef = useRef<HTMLDivElement>(null);

  // Close on Escape key
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  // Fetch timeline on drawer open (with cache)
  useEffect(() => {
    if (!isOpen || !clause) {
      setTimeline(null);
      return;
    }

    const key = clause.clause_key;
    if (timelineCache.has(key)) {
      setTimeline(timelineCache.get(key)!);
      return;
    }

    let cancelled = false;
    setLoadingLineage(true);

    api
      .getTimeline(key, undefined, use_mock)
      .then((res) => {
        if (!cancelled) {
          timelineCache.set(key, res);
          setTimeline(res);
          setLoadingLineage(false);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setLoadingLineage(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [isOpen, clause, use_mock]);

  if (!isOpen || !clause) return null;

  const tag = getTemporalTag(clause.valid_from, clause.valid_to, asOf);
  const isCurrentlyInForce = tag === 'VALID';

  // Find inbound edge for this specific clause id
  let inboundEdge = null;
  if (timeline) {
    for (const v of timeline.versions) {
      if (v.clause.id === clause.id && v.inbound.length > 0) {
        inboundEdge = v.inbound[0];
        break;
      }
      // Also match by text_hash / valid_from if id differs across mock runs
      if (v.clause.clause_key === clause.clause_key && v.clause.valid_from === clause.valid_from && v.inbound.length > 0) {
        inboundEdge = v.inbound[0];
      }
    }
  }

  // Generate curl command
  const curlCmd = buildCurlCommand(isChronosColumn ? '/api/v1/search' : '/api/v1/search/baseline', {
    method: 'POST',
    body: {
      query,
      as_of: asOf,
      top_k,
      title: clause.title,
      section: clause.section_number,
    },
  });

  const handleCopyCurl = () => {
    navigator.clipboard.writeText(curlCmd);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const vFrom = formatDateISO(clause.valid_from);
  const vTo = clause.valid_to ? formatDateISO(clause.valid_to) : null;

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-50 overflow-hidden">
        {/* Backdrop */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          onClick={onClose}
          className="absolute inset-0 bg-ink-950/70 backdrop-blur-sm"
        />

        {/* Slide-in Drawer Container */}
        <div className="absolute inset-y-0 right-0 max-w-full flex pl-10">
          <motion.div
            ref={drawerRef}
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', damping: 28, stiffness: 280 }}
            className="w-screen max-w-lg bg-ink-900 border-l border-white/10 text-paper p-6 sm:p-8 flex flex-col justify-between overflow-y-auto shadow-2xl relative"
            role="dialog"
            aria-modal="true"
            aria-label="Provenance Details"
          >
            {/* Header */}
            <div className="space-y-6">
              <div className="flex items-center justify-between border-b border-white/10 pb-4">
                <div className="flex flex-col">
                  <span className="font-mono text-xs uppercase tracking-wider text-amber font-semibold">
                    Audit & Provenance
                  </span>
                  <h3 className="font-serif text-2xl font-bold text-paper">
                    Why is this result legitimate?
                  </h3>
                </div>
                <button
                  onClick={onClose}
                  className="p-1.5 rounded-lg text-muted hover:text-paper hover:bg-white/5 transition-colors"
                  aria-label="Close drawer"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              {/* 1. Verdict */}
              <div className="rounded-xl p-4 bg-ink-950 border border-white/5 space-y-2">
                <span className="text-[11px] font-mono text-muted uppercase tracking-wider">
                  Temporal Verdict
                </span>
                {isCurrentlyInForce ? (
                  <div className="flex items-center gap-2 text-amber font-medium">
                    <ShieldCheck className="w-5 h-5 text-amber flex-shrink-0" />
                    <span>
                      In force on <strong>{formatDateHuman(asOf)}</strong> ({vFrom} → {vTo || 'open-ended'})
                    </span>
                  </div>
                ) : tag === 'EXPIRED' ? (
                  <div className="space-y-1.5 text-ember font-medium">
                    <div className="flex items-center gap-2">
                      <AlertOctagon className="w-5 h-5 text-ember flex-shrink-0" />
                      <span>EXPIRED on {formatDateHuman(asOf)}</span>
                    </div>
                    <p className="text-xs text-ember/80 font-mono pl-7">
                      Fails predicate: <code className="text-ember font-bold">valid_to &gt; '{asOf}'</code> (closed on {vTo})
                    </p>
                  </div>
                ) : (
                  <div className="space-y-1.5 text-ember font-medium">
                    <div className="flex items-center gap-2">
                      <Clock className="w-5 h-5 text-ember flex-shrink-0" />
                      <span>FUTURE relative to {formatDateHuman(asOf)}</span>
                    </div>
                    <p className="text-xs text-ember/80 font-mono pl-7">
                      Fails predicate: <code className="text-ember font-bold">valid_from &lt;= '{asOf}'</code> (starts on {vFrom})
                    </p>
                  </div>
                )}
              </div>

              {/* 2. SQL Predicate */}
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs font-mono text-muted">
                  <span>Exact SQL Predicate</span>
                  <span className="text-[11px] text-teal">applied before ranking</span>
                </div>
                <div className="rounded-lg p-3.5 bg-ink-950 border border-white/5 font-mono text-xs text-amber-200/90 leading-relaxed overflow-x-auto shadow-inner">
                  <div className="text-teal font-semibold">WHERE</div>
                  <div className="pl-4">
                    valid_from &lt;= <span className="text-amber">'{asOf}'</span>
                  </div>
                  <div className="pl-2 text-teal font-semibold">AND</div>
                  <div className="pl-4">
                    (valid_to <span className="text-teal">IS NULL</span> OR valid_to &gt; <span className="text-amber">'{asOf}'</span>)
                  </div>
                </div>
              </div>

              {/* 3. Score Type */}
              <div className="rounded-lg p-3.5 bg-ink-950 border border-white/5 flex items-center justify-between text-xs font-mono">
                <span className="text-muted">Ranking Metric:</span>
                <span className="text-paper">
                  {clause.match_mode === 'vector' ? 'Cosine similarity (Vector)' : 'ts_rank (Keyword ILIKE)'}
                  {clause.score !== null && clause.score !== undefined && (
                    <strong className="text-amber ml-2">{(clause.score).toFixed(4)}</strong>
                  )}
                </span>
              </div>

              {/* 4. Clause Record Fields */}
              <div className="space-y-2">
                <span className="text-xs font-mono text-muted uppercase tracking-wider">
                  Database Record
                </span>
                <div className="rounded-lg p-3.5 bg-ink-950 border border-white/5 font-mono text-xs space-y-2">
                  <div className="flex justify-between">
                    <span className="text-muted">Clause Key:</span>
                    <span className="text-paper font-semibold">{clause.clause_key}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted">Valid From:</span>
                    <span className="text-paper">{vFrom}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted">Valid To:</span>
                    <span className="text-paper">{vTo || 'NULL (active)'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted">Transaction Time:</span>
                    <span className="text-paper">
                      {clause.transaction_time ? formatDateISO(clause.transaction_time) : 'not recorded'}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted">Text Hash:</span>
                    <span className="text-paper-dim">{clause.text_hash ? clause.text_hash.slice(0, 16) : '—'}</span>
                  </div>
                </div>
              </div>

              {/* 5. Lineage (on-demand fetched) */}
              <div className="space-y-2">
                <span className="text-xs font-mono text-muted uppercase tracking-wider flex items-center gap-1.5">
                  <GitCommit className="w-3.5 h-3.5 text-teal" />
                  Lineage Transition
                </span>
                <div className="rounded-lg p-3.5 bg-ink-950 border border-white/5 font-mono text-xs">
                  {loadingLineage ? (
                    <span className="text-muted flex items-center gap-1.5 animate-pulse">
                      <Database className="w-3 h-3" /> Fetching version transition...
                    </span>
                  ) : inboundEdge ? (
                    <div className="space-y-1.5">
                      <div className="flex justify-between">
                        <span className="text-muted">Transition:</span>
                        <span className="text-teal font-semibold">{inboundEdge.transition_type}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-muted">Commit SHA:</span>
                        <span className="text-amber font-mono">{inboundEdge.commit_sha.slice(0, 10)}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-muted">Confidence:</span>
                        <span className="text-paper">
                          {Math.round(inboundEdge.confidence_score * 100)}%
                        </span>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-center gap-2 text-paper-dim">
                      <span className="px-2 py-0.5 rounded bg-white/5 text-amber text-[11px]">initial version</span>
                      <span className="text-muted text-[11px]">(No inbound transition edge)</span>
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* 6. Copy as curl */}
            <div className="pt-6 border-t border-white/10 mt-6 space-y-2">
              <button
                onClick={handleCopyCurl}
                className="w-full py-2.5 px-4 rounded-xl bg-ink-800 border border-white/10 hover:border-amber/40 hover:text-amber text-xs font-mono transition-colors flex items-center justify-center gap-2"
              >
                {copied ? (
                  <>
                    <Check className="w-4 h-4 text-teal" />
                    <span className="text-teal font-semibold">Copied cURL to clipboard!</span>
                  </>
                ) : (
                  <>
                    <Copy className="w-4 h-4 text-muted" />
                    <span>Copy-as-cURL command</span>
                  </>
                )}
              </button>
            </div>
          </motion.div>
        </div>
      </div>
    </AnimatePresence>
  );
};
