import React, { useState, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  ChevronDown,
  ChevronUp,
  Loader2,
  CheckCircle2,
  AlertOctagon,
  AlertTriangle,
  Sparkles,
  ShieldCheck,
  ShieldAlert,
  Send,
} from 'lucide-react';
import { clsx } from 'clsx';
import { api, ApiError } from '../api/client';
import { useChronosStore } from '../store/useChronosStore';
import type { AnswerMode, AnswerResponse } from '../api/types';

export const AnswerCard: React.FC = () => {
  const {
    as_of,
    query,
    top_k,
    use_mock,
    answer_mode,
    setAnswerMode,
  } = useChronosStore();

  const [open, setOpen] = useState(false);
  const [question, setQuestion] = useState(query);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AnswerResponse | null>(null);

  const handleAsk = useCallback(async () => {
    const q = question.trim();
    if (!q) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.askAnswer(
        { question: q, as_of, mode: answer_mode, top_k },
        undefined,
        use_mock
      );
      setResult(res);
    } catch (err) {
      setResult(null);
      setError(err instanceof ApiError ? err.detail : 'Answer request failed');
    } finally {
      setLoading(false);
    }
  }, [question, as_of, answer_mode, top_k, use_mock]);

  const handleToggleOpen = () => {
    setOpen((v) => {
      const next = !v;
      if (next && !question.trim()) setQuestion(query);
      return next;
    });
  };

  const modeChip = (m: AnswerMode, label: string, hint: string) => (
    <button
      type="button"
      onClick={() => setAnswerMode(m)}
      title={hint}
      className={clsx(
        'px-3 py-1.5 rounded-lg text-xs font-mono border transition-all',
        answer_mode === m
          ? 'bg-amber/20 border-amber text-amber font-semibold shadow-[0_0_10px_rgba(255,176,0,0.15)]'
          : 'bg-ink-900 border-white/10 text-muted hover:text-paper hover:border-white/25'
      )}
    >
      {label}
    </button>
  );

  const renderResult = () => {
    if (error) {
      return (
        <div className="p-4 rounded-xl bg-ember/15 border border-ember/30 text-ember flex items-start gap-3 text-sm">
          <AlertTriangle className="w-4 h-4 mt-0.5 flex-shrink-0" />
          <div className="font-mono text-xs">{error}</div>
        </div>
      );
    }
    if (!result) return null;

    const isParseFailed = result.parse_status === 'failed';
    const looksAbstained =
      result.answer.toLowerCase().trim().replace(/\.$/, '') === 'insufficient evidence';
    const isAbstained = (result.abstained || looksAbstained) && !isParseFailed;

    return (
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        className="rounded-xl border border-white/10 bg-ink-900/60 p-5 space-y-4"
      >
        {/* Badge row */}
        <div className="flex flex-wrap items-center gap-2">
          {isParseFailed ? (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-semibold bg-ember/20 text-ember border border-ember/40">
              <AlertOctagon className="w-3.5 h-3.5" />
              PARSE FAILED
            </span>
          ) : isAbstained ? (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-semibold bg-amber/20 text-amber border border-amber/40">
              <ShieldAlert className="w-3.5 h-3.5" />
              ABSTAINED
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-semibold bg-teal/15 text-teal border border-teal/40">
              <CheckCircle2 className="w-3.5 h-3.5" />
              ANSWERED
            </span>
          )}

          <span className="font-mono text-[11px] text-muted">
            mode: <span className="text-paper">{result.mode}</span>
          </span>
          <span className="font-mono text-[11px] text-muted">
            as_of: <span className="text-paper">{result.as_of}</span>
          </span>
        </div>

        {/* Answer text */}
        <p className="font-serif text-base leading-relaxed text-paper">
          {result.answer || '(empty response)'}
        </p>

        {/* Citations */}
        {result.citations.length > 0 && (
          <div className="space-y-1.5">
            <div className="text-[11px] font-mono text-muted uppercase tracking-wider">
              Citations ({result.citations.length})
            </div>
            <div className="flex flex-wrap gap-2">
              {result.citation_verification.length > 0
                ? result.citation_verification.map((c, i) => (
                    <span
                      key={`${c.clause_key}-${i}`}
                      className={clsx(
                        'inline-flex items-center gap-1 px-2 py-0.5 rounded font-mono text-[11px] border',
                        c.verified
                          ? 'bg-teal/10 border-teal/40 text-teal'
                          : 'bg-ember/10 border-ember/40 text-ember line-through'
                      )}
                    >
                      {c.verified ? (
                        <ShieldCheck className="w-3 h-3" />
                      ) : (
                        <ShieldAlert className="w-3 h-3" />
                      )}
                      {c.clause_key}
                    </span>
                  ))
                : result.citations.map((k) => (
                    <span
                      key={k}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded font-mono text-[11px] border bg-teal/10 border-teal/40 text-teal"
                    >
                      <ShieldCheck className="w-3 h-3" />
                      {k}
                    </span>
                  ))}
            </div>
          </div>
        )}

        {/* Retrieved clause keys */}
        {result.retrieved_clause_keys.length > 0 && (
          <div className="space-y-1">
            <div className="text-[11px] font-mono text-muted uppercase tracking-wider">
              Retrieved clauses ({result.retrieved_clause_keys.length})
            </div>
            <div className="flex flex-wrap gap-1.5">
              {result.retrieved_clause_keys.map((k) => (
                <span
                  key={k}
                  className="px-1.5 py-0.5 rounded bg-ink-800 border border-white/5 text-muted font-mono text-[10px]"
                >
                  {k}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* Metadata footer */}
        <div className="pt-3 border-t border-white/5 flex flex-wrap gap-x-4 gap-y-1 text-[11px] font-mono text-muted">
          <span>
            provider: <span className="text-paper">{result.provider}</span>
          </span>
          <span>
            model: <span className="text-paper">{result.model}</span>
          </span>
          <span>
            latency:{' '}
            <span className="text-paper">{result.latency_ms.toFixed(0)} ms</span>
          </span>
          <span>
            parse_failures:{' '}
            <span className={clsx(result.parse_failures > 0 ? 'text-ember' : 'text-paper')}>
              {result.parse_failures}
            </span>
          </span>
          <span>
            truncated:{' '}
            <span className={clsx(result.truncated ? 'text-ember' : 'text-paper')}>
              {result.truncated ? 'true' : 'false'}
            </span>
          </span>
        </div>
      </motion.div>
    );
  };

  return (
    <div className="w-full rounded-2xl border border-white/10 bg-ink-900/40 backdrop-blur-sm overflow-hidden">
      {/* Header */}
      <button
        type="button"
        onClick={handleToggleOpen}
        className="w-full flex items-center justify-between px-5 py-3 hover:bg-white/[0.02] transition-colors"
      >
        <div className="flex items-center gap-2.5">
          <Sparkles className="w-4 h-4 text-amber" />
          <span className="font-serif text-base sm:text-lg font-semibold text-paper">
            Ask this corpus
          </span>
          <span className="hidden sm:inline font-mono text-[11px] text-muted">
            grounded answer via local LLM
          </span>
        </div>
        {open ? (
          <ChevronUp className="w-4 h-4 text-muted" />
        ) : (
          <ChevronDown className="w-4 h-4 text-muted" />
        )}
      </button>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25 }}
            className="border-t border-white/5"
          >
            <div className="p-5 space-y-4">
              {/* Question input + Ask */}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleAsk();
                }}
                className="flex gap-2"
              >
                <input
                  type="text"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask a question grounded in the retrieved clauses..."
                  className="flex-1 px-3.5 py-2.5 rounded-xl bg-ink-950 border border-white/10 text-paper font-mono text-sm placeholder:text-muted/60 focus:outline-none focus:border-amber/60 focus:ring-1 focus:ring-amber/40 transition-colors"
                  disabled={loading}
                />
                <button
                  type="submit"
                  disabled={loading || !question.trim()}
                  className="px-5 py-2.5 rounded-xl bg-amber text-ink-950 font-sans font-semibold text-sm hover:bg-amber/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-2 shadow-lg shadow-amber/10"
                >
                  {loading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Asking…</span>
                    </>
                  ) : (
                    <>
                      <Send className="w-4 h-4" />
                      <span>Ask</span>
                    </>
                  )}
                </button>
              </form>

              {/* Mode toggle + as_of */}
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-[11px] font-mono text-muted uppercase tracking-wider">
                  Mode:
                </span>
                {modeChip(
                  'chronos',
                  'chronos',
                  'Bitemporal pre-filter — only clauses in force on as_of'
                )}
                {modeChip(
                  'unfiltered_prompted',
                  'unfiltered_prompted',
                  'Same prompt template, no temporal filter on retrieval'
                )}
                <span className="ml-auto text-[11px] font-mono text-muted">
                  as_of: <span className="text-paper">{as_of}</span>
                </span>
              </div>

              {/* Loading indicator */}
              {loading && (
                <div className="flex items-center gap-2 text-xs font-mono text-muted py-2">
                  <Loader2 className="w-3.5 h-3.5 animate-spin text-amber" />
                  <span>
                    Running {answer_mode} retrieval and calling local model
                    (CPU inference can take 5–40 s)…
                  </span>
                </div>
              )}

              {/* Result */}
              <AnimatePresence mode="wait">
                {!loading && renderResult()}
              </AnimatePresence>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};