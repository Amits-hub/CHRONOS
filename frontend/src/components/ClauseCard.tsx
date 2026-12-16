import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { clsx } from 'clsx';
import { ShieldCheck, AlertOctagon, Clock, ChevronDown, ChevronUp, Hash, History } from 'lucide-react';
import { ClauseOut, TemporalTag } from '../api/types';
import { formatDateHuman, getTemporalTag } from '../utils/date';

interface ClauseCardProps {
  clause: ClauseOut;
  asOf: string;
  isChronosColumn?: boolean;
  onOpenProvenance?: (clause: ClauseOut, isChronos: boolean) => void;
  onViewTimeline?: (clauseKey: string) => void;
}

export const ClauseCard: React.FC<ClauseCardProps> = ({
  clause,
  asOf,
  isChronosColumn = false,
  onOpenProvenance,
  onViewTimeline,
}) => {
  const [expanded, setExpanded] = useState(false);
  const tag: TemporalTag = getTemporalTag(clause.valid_from, clause.valid_to, asOf);
  const isInvalid = tag === 'EXPIRED' || tag === 'FUTURE';

  const validFromFormatted = formatDateHuman(clause.valid_from);
  const validToFormatted = clause.valid_to ? formatDateHuman(clause.valid_to) : 'Still in force';

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 10 }}
      animate={{
        opacity: 1,
        y: 0,
        x: !isChronosColumn && isInvalid ? -4 : 0,
      }}
      exit={{ opacity: 0, scale: 0.95 }}
      transition={{ duration: 0.25 }}
      className={clsx(
        'rounded-lg p-4 sm:p-5 relative transition-all duration-200 border text-ink-950 shadow-sm',
        isInvalid && !isChronosColumn
          ? 'clause-paper-expired border-ember/40 shadow-[0_0_10px_rgba(255,93,58,0.15)]'
          : 'clause-paper border-amber/30 hover:border-amber/60 hover:shadow-md'
      )}
    >
      {/* Top Header: Tag Badge + Clause Key + Score */}
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3 border-b border-black/10 pb-2">
        <div className="flex items-center gap-2">
          {/* Status Tag */}
          {tag === 'VALID' ? (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-semibold bg-amber/20 text-ink-950 border border-amber/40 shadow-sm">
              <ShieldCheck className="w-3.5 h-3.5 text-amber-600" />
              VALID
            </span>
          ) : tag === 'EXPIRED' ? (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-semibold bg-ember/20 text-ember-900 border border-ember/40 shadow-sm">
              <AlertOctagon className="w-3.5 h-3.5 text-ember" />
              EXPIRED
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-semibold bg-ember/20 text-ember-900 border border-ember/40 shadow-sm">
              <Clock className="w-3.5 h-3.5 text-ember" />
              FUTURE
            </span>
          )}

          {/* Clause Key */}
          <span className="font-mono text-xs font-semibold px-2 py-0.5 bg-black/5 rounded text-ink-800">
            {clause.clause_key}
          </span>
        </div>

        {/* Score & Match Mode */}
        <div className="flex items-center gap-2 text-[11px] font-mono text-ink-800/80">
          {clause.match_mode && (
            <span className="capitalize px-1.5 py-0.5 rounded bg-black/5 text-[10px]">
              {clause.match_mode}
            </span>
          )}
          {clause.score !== undefined && clause.score !== null && (
            <span title="Retrieval relevance score">
              Score: <strong className="text-ink-950">{(clause.score).toFixed(3)}</strong>
            </span>
          )}
        </div>
      </div>

      {/* Clause Text with Strike-through sweep if invalid on left (Polish fix 7: 1px line, 60% opacity) */}
      <div className="relative">
        <p
          className={clsx(
            'font-serif text-sm sm:text-base leading-relaxed transition-all',
            !expanded && 'line-clamp-4',
            isInvalid && !isChronosColumn
              ? 'line-through decoration-ember decoration-1 text-ink-950/60'
              : 'text-ink-950'
          )}
        >
          <span className="font-sans font-bold text-xs uppercase tracking-wide text-amber-800 mr-1.5 select-none">
            § {clause.section_number} ({clause.reconstructed_path}):
          </span>
          {clause.normalized_text}
        </p>

        {/* Expand / Collapse toggle */}
        {clause.normalized_text.length > 220 && (
          <button
            onClick={() => setExpanded(!expanded)}
            className="mt-2 text-xs font-mono text-ink-800/70 hover:text-ink-950 flex items-center gap-1"
          >
            {expanded ? (
              <>
                <span>Collapse</span>
                <ChevronUp className="w-3.5 h-3.5" />
              </>
            ) : (
              <>
                <span>Read full clause</span>
                <ChevronDown className="w-3.5 h-3.5" />
              </>
            )}
          </button>
        )}
      </div>

      {/* Bottom validity range bar & action links */}
      <div className="mt-4 pt-2.5 border-t border-black/10 flex flex-wrap items-center justify-between gap-2 text-xs font-mono text-ink-800/80">
        <div className="flex items-center gap-1.5 text-[11px]">
          <span className="text-muted/80">Valid:</span>
          <span className="font-semibold text-ink-950">{validFromFormatted}</span>
          <span>→</span>
          <span className={clsx(clause.valid_to ? 'text-ink-950' : 'text-amber-800 font-semibold')}>
            {validToFormatted}
          </span>
        </div>

        {/* Action Links: Provenance Drawer + Timeline Link */}
        <div className="flex items-center gap-3">
          {onViewTimeline && (
            <button
              onClick={() => onViewTimeline(clause.clause_key)}
              className="text-[11px] text-ink-800 hover:text-amber-800 flex items-center gap-1 font-mono transition-colors"
              title={`View timeline for ${clause.clause_key}`}
            >
              <History className="w-3 h-3 text-teal" />
              <span>Timeline</span>
            </button>
          )}

          {onOpenProvenance && (
            <button
              onClick={() => onOpenProvenance(clause, isChronosColumn)}
              className={clsx(
                'text-[11px] flex items-center gap-1 font-mono font-medium transition-colors',
                isChronosColumn
                  ? 'text-amber-800 hover:text-amber-950 underline decoration-amber/50'
                  : 'text-ink-700 hover:text-ink-950 underline decoration-black/30'
              )}
              title="Open audit & provenance drawer"
            >
              <Hash className="w-3 h-3" />
              <span>{isChronosColumn ? 'Why legitimate?' : 'Audit validity'}</span>
            </button>
          )}
        </div>
      </div>
    </motion.div>
  );
};
