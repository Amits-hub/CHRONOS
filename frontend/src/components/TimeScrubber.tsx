import React, { useRef, useCallback } from 'react';
import { ChevronLeft, ChevronRight, History } from 'lucide-react';
import { formatDateISO, parseDate } from '../utils/date';
import { RollingDate } from './RollingDate';

export const KNOWN_RELEASES = [
  '2015-12-18',
  '2022-05-04',
  '2022-12-29',
];

const MIN_DATE_STR = '2015-01-01';
const MAX_DATE_STR = '2025-12-31';
const MIN_TIME = new Date('2015-01-01T00:00:00Z').getTime();
const MAX_TIME = new Date('2025-12-31T00:00:00Z').getTime();
const TOTAL_SPAN = MAX_TIME - MIN_TIME;

function dateToRatio(dateStr: string): number {
  const d = parseDate(dateStr);
  if (!d) return 0;
  const clamped = Math.max(MIN_TIME, Math.min(MAX_TIME, d.getTime()));
  return (clamped - MIN_TIME) / TOTAL_SPAN;
}

function ratioToDate(ratio: number): string {
  const clamped = Math.max(0, Math.min(1, ratio));
  const time = MIN_TIME + clamped * TOTAL_SPAN;
  const d = new Date(time);
  return formatDateISO(d);
}

interface TimeScrubberProps {
  asOf: string;
  onDateChange: (newDate: string) => void;
  releases?: string[];
}

export const TimeScrubber: React.FC<TimeScrubberProps> = ({
  asOf,
  onDateChange,
  releases,
}) => {
  const activeReleases = releases && releases.length > 0 ? releases : KNOWN_RELEASES;
  const trackRef = useRef<HTMLDivElement>(null);

  const isDragging = useRef(false);

  const currentRatio = dateToRatio(asOf);
  const currentPercent = Math.max(0, Math.min(100, currentRatio * 100));

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    isDragging.current = true;
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    updateFromPointer(e.clientX);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!isDragging.current) return;
    updateFromPointer(e.clientX);
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    isDragging.current = false;
    try {
      (e.target as HTMLElement).releasePointerCapture(e.pointerId);
    } catch {
      // ignore
    }
  };

  const updateFromPointer = useCallback(
    (clientX: number) => {
      if (!trackRef.current) return;
      const rect = trackRef.current.getBoundingClientRect();
      const rawRatio = (clientX - rect.left) / rect.width;
      const dateStr = ratioToDate(rawRatio);
      onDateChange(dateStr);
    },
    [onDateChange]
  );

  const handleKeyDown = (e: React.KeyboardEvent) => {
    const curDate = parseDate(asOf) || new Date('2018-06-01T00:00:00Z');
    let deltaDays = 0;

    if (e.key === 'ArrowLeft') {
      deltaDays = e.shiftKey ? -30 : -1;
    } else if (e.key === 'ArrowRight') {
      deltaDays = e.shiftKey ? 30 : 1;
    } else if (e.key === 'PageDown') {
      deltaDays = -90;
    } else if (e.key === 'PageUp') {
      deltaDays = 90;
    } else if (e.key === 'Home') {
      onDateChange(MIN_DATE_STR);
      e.preventDefault();
      return;
    } else if (e.key === 'End') {
      onDateChange(MAX_DATE_STR);
      e.preventDefault();
      return;
    } else {
      return;
    }

    e.preventDefault();
    const newTime = curDate.getTime() + deltaDays * 24 * 60 * 60 * 1000;
    const clampedTime = Math.max(MIN_TIME, Math.min(MAX_TIME, newTime));
    onDateChange(formatDateISO(new Date(clampedTime)));
  };

  const jumpPrev = () => {
    const sorted = [...activeReleases].sort();
    const cur = asOf;
    for (let i = sorted.length - 1; i >= 0; i--) {
      if (sorted[i] < cur) {
        onDateChange(sorted[i]);
        return;
      }
    }
    onDateChange(sorted[0]);
  };

  const jumpNext = () => {
    const sorted = [...activeReleases].sort();
    const cur = asOf;
    for (let i = 0; i < sorted.length; i++) {
      if (sorted[i] > cur) {
        onDateChange(sorted[i]);
        return;
      }
    }
    onDateChange(sorted[sorted.length - 1]);
  };

  // Year markers across timeline
  const years = [2015, 2017, 2019, 2021, 2023, 2025];

  return (
    <div className="w-full flex flex-col items-center select-none py-2">
      {/* Date Readout with rolling digits */}
      <div className="mb-4 flex flex-col items-center">
        <RollingDate asOf={asOf} />
      </div>

      {/* Scrubber Navigation Controls & Jump Buttons */}
      <div className="w-full flex items-center justify-between mb-3 text-xs text-muted font-mono px-1">
        <button
          onClick={jumpPrev}
          className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-ink-900 border border-white/10 hover:border-amber/40 hover:text-amber transition-colors"
          title="Jump to previous eCFR release"
        >
          <ChevronLeft className="w-3.5 h-3.5" />
          <span>Prev change</span>
        </button>

        <div className="flex items-center gap-2 text-[11px] text-muted hidden sm:flex">
          <History className="w-3.5 h-3.5 text-amber" />
          <span>Drag playhead or use ← / → (Hold Shift for ±30d)</span>
        </div>

        <button
          onClick={jumpNext}
          className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-ink-900 border border-white/10 hover:border-amber/40 hover:text-amber transition-colors"
          title="Jump to next eCFR release"
        >
          <span>Next change</span>
          <ChevronRight className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Main Ruler & Track Container */}
      <div
        ref={trackRef}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        className="w-full h-16 relative cursor-ew-resize touch-none flex flex-col justify-end group pb-2"
        role="slider"
        tabIndex={0}
        aria-label="eCFR Point-in-time Date Scrubber"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(currentPercent)}
        aria-valuetext={asOf}
        onKeyDown={handleKeyDown}
      >
        {/* Horizontal ruler bar */}
        <div className="w-full h-1.5 bg-ink-800 rounded-full relative overflow-visible border border-white/5">
          {/* Active elapsed trail */}
          <div
            className="absolute left-0 top-0 bottom-0 bg-gradient-to-r from-amber/30 to-amber/80 rounded-full"
            style={{ width: `${currentPercent}%` }}
          />

          {/* Minor Year Ticks on the bar */}
          {years.map((y) => {
            const yrPercent = dateToRatio(`${y}-01-01`) * 100;
            return (
              <div
                key={`yr-${y}`}
                className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 w-0.5 h-2 bg-white/25 rounded-full pointer-events-none"
                style={{ left: `${yrPercent}%` }}
              />
            );
          })}

          {/* Release Date Ticks on the bar (brighter, taller, interactive) */}
          {activeReleases.map((rel) => {
            const relPercent = dateToRatio(rel) * 100;
            const isSelected = rel === asOf;
            return (
              <div
                key={rel}
                className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 cursor-pointer z-10 py-2"
                style={{ left: `${relPercent}%` }}
                onClick={(e) => {
                  e.stopPropagation();
                  onDateChange(rel);
                }}
                title={`eCFR Release: ${rel}`}
              >
                <div
                  className={`w-1.5 rounded-full transition-all duration-200 border ${
                    isSelected
                      ? 'h-4 bg-amber border-ink-950 scale-125 shadow-[0_0_10px_#ffb000]'
                      : 'h-3.5 bg-teal border-ink-950/80 hover:bg-amber hover:scale-110 shadow-sm'
                  }`}
                />
              </div>
            );
          })}
        </div>

        {/* Playhead Hairline + Thumb */}
        <div
          className="absolute top-0 bottom-0 pointer-events-none z-20 transition-transform duration-75"
          style={{
            left: `${currentPercent}%`,
            transform: 'translateX(-50%)',
          }}
        >
          {/* Vertical Glowing Amber Hairline */}
          <div className="w-0.5 h-full bg-amber mx-auto playhead-hairline shadow-[0_0_12px_rgba(255,176,0,0.8)]" />

          {/* Top Playhead Triangle / Flag */}
          <div className="absolute top-0 left-1/2 -translate-x-1/2 -translate-y-1 w-3 h-3 bg-amber rotate-45 rounded-sm shadow-md" />

          {/* Bottom Thumb Handle */}
          <div className="absolute bottom-0 left-1/2 -translate-x-1/2 translate-y-1 w-3.5 h-3.5 bg-amber rounded-full border-2 border-ink-950 shadow-lg" />
        </div>

        {/* Year labels below ruler */}
        <div className="w-full flex justify-between text-[10px] font-mono text-muted/70 pt-2 px-1">
          {years.map((y) => (
            <span key={y}>{y}</span>
          ))}
        </div>
      </div>
    </div>
  );
};
