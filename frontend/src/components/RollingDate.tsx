import React from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { formatDateHuman } from '../utils/date';

interface RollingDateProps {
  asOf: string;
}

export const RollingDate: React.FC<RollingDateProps> = ({ asOf }) => {
  const formatted = formatDateHuman(asOf);
  const parts = formatted.split(' ');
  const month = parts[0] || '';
  const day = parts[1] || '';
  const year = parts[2] || '';

  return (
    <div className="flex items-center justify-center gap-1 font-serif text-3xl sm:text-5xl md:text-6xl text-paper tracking-tight select-none">
      <AnimatePresence mode="wait">
        <motion.span
          key={month}
          initial={{ opacity: 0, y: -6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: 6 }}
          transition={{ duration: 0.18 }}
          className="text-amber drop-shadow-[0_0_12px_rgba(255,176,0,0.35)]"
        >
          {month}
        </motion.span>
      </AnimatePresence>

      <AnimatePresence mode="wait">
        <motion.span
          key={day}
          initial={{ opacity: 0, y: -6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: 6 }}
          transition={{ duration: 0.18 }}
          className="text-paper mx-1"
        >
          {day}
        </motion.span>
      </AnimatePresence>

      <AnimatePresence mode="wait">
        <motion.span
          key={year}
          initial={{ opacity: 0, y: -6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: 6 }}
          transition={{ duration: 0.18 }}
          className="text-paper-dim"
        >
          {year}
        </motion.span>
      </AnimatePresence>

      <span className="font-mono text-xs sm:text-sm text-amber/80 tracking-widest uppercase ml-3 px-2 py-0.5 rounded bg-amber/10 border border-amber/30 self-center">
        {asOf}
      </span>
    </div>
  );
};

