import React from 'react';
import { motion } from 'framer-motion';
import { AlertTriangle, ShieldCheck } from 'lucide-react';

interface LeakageCounterProps {
  leakedCount: number;
  totalHits: number;
  isChronos?: boolean;
}

export const LeakageCounter: React.FC<LeakageCounterProps> = ({
  leakedCount,
  totalHits,
  isChronos = false,
}) => {
  if (isChronos) {
    if (leakedCount === 0) {
      return (
        <motion.div
          animate={{ scale: [1, 1.02, 1] }}
          transition={{ duration: 3, repeat: Infinity, ease: 'easeInOut' }}
          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber/15 border border-amber/40 text-amber text-xs font-mono font-medium shadow-[0_0_12px_rgba(255,176,0,0.2)]"
        >
          <ShieldCheck className="w-4 h-4 text-amber" />
          <span>0 leaked — 100% in force on this date</span>
        </motion.div>
      );
    }

    // Honest display if CHRONOS ever leaks
    return (
      <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-ember/20 border border-ember text-ember text-xs font-mono font-medium">
        <AlertTriangle className="w-4 h-4" />
        <span>{leakedCount} leaked (anomaly)</span>
      </div>
    );
  }

  // Left Standard RAG counter
  const percent = totalHits > 0 ? Math.round((leakedCount / totalHits) * 100) : 0;

  return (
    <div
      className={`inline-flex items-center gap-2 px-3 py-1 rounded-full border text-xs font-mono font-medium transition-colors ${
        leakedCount > 0
          ? 'bg-ember/15 border-ember/40 text-ember shadow-[0_0_12px_rgba(255,93,58,0.2)]'
          : 'bg-ink-800 border-white/10 text-muted'
      }`}
    >
      <AlertTriangle className={`w-3.5 h-3.5 ${leakedCount > 0 ? 'text-ember' : 'text-muted'}`} />
      <span>
        Temporal leakage:{' '}
        <motion.strong
          key={leakedCount}
          initial={{ opacity: 0, y: -4 }}
          animate={{ opacity: 1, y: 0 }}
          className="text-white font-bold"
        >
          {leakedCount}
        </motion.strong>{' '}
        of {totalHits} ({percent}%)
      </span>
    </div>
  );
};
