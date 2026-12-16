import React, { useState } from 'react';
import { TimelineVersionOut } from '../api/types';
import { formatDateISO, parseDate } from '../utils/date';

const MIN_TIME = new Date('2014-01-01T00:00:00Z').getTime();
const MAX_TIME = new Date('2025-12-31T00:00:00Z').getTime();
const TOTAL_SPAN = MAX_TIME - MIN_TIME;

export function getTransitionInfo(type: string | undefined) {
  if (!type) {
    return { color: '#ffb000', label: 'initial version', bgClass: 'bg-amber/20 text-amber' };
  }
  const u = type.toUpperCase();
  if (u === 'ADD' || u === 'EXACT') {
    return { color: '#ffb000', label: u, bgClass: 'bg-amber/20 text-amber' };
  }
  if (u === 'SUBSTANTIVE_EDIT') {
    return { color: '#3fd0c9', label: 'SUBSTANTIVE_EDIT', bgClass: 'bg-teal/20 text-teal' };
  }
  if (u === 'COSMETIC') {
    return { color: '#7a8599', label: 'COSMETIC', bgClass: 'bg-muted/30 text-paper-dim' };
  }
  if (u === 'RENUMBER' || u === 'SPLIT' || u === 'MERGE') {
    return { color: '#818cf8', label: u, bgClass: 'bg-indigo-500/20 text-indigo-300' };
  }
  if (u === 'DELETE') {
    return { color: '#ff5d3a', label: 'DELETE', bgClass: 'bg-ember/20 text-ember' };
  }
  return { color: '#3fd0c9', label: type, bgClass: 'bg-teal/20 text-teal' };
}

interface TimelineGanttProps {
  versions: TimelineVersionOut[];
  asOf: string;
  selectedIndex: number | null;
  onSelectVersion: (index: number) => void;
}

export const TimelineGantt: React.FC<TimelineGanttProps> = ({
  versions,
  asOf,
  selectedIndex,
  onSelectVersion,
}) => {
  const [hoveredIndex, setHoveredIndex] = useState<number | null>(null);

  const chartWidth = 860;
  const paddingLeft = 60;
  const usableWidth = chartWidth - paddingLeft - 40;
  const rowHeight = 44;
  const chartHeight = Math.max(220, versions.length * rowHeight + 80);

  const timeToX = (time: number) => {
    const ratio = Math.max(0, Math.min(1, (time - MIN_TIME) / TOTAL_SPAN));
    return paddingLeft + ratio * usableWidth;
  };

  const asOfTime = (parseDate(asOf) || new Date()).getTime();
  const playheadX = timeToX(asOfTime);

  // Check if playhead intersects any version
  let activeVersionIndex: number | null = null;
  versions.forEach((v, idx) => {
    const vFrom = new Date(v.clause.valid_from).getTime();
    const vTo = v.clause.valid_to ? new Date(v.clause.valid_to).getTime() : Infinity;
    if (vFrom <= asOfTime && asOfTime < vTo) {
      activeVersionIndex = idx;
    }
  });

  const years = [2014, 2016, 2018, 2020, 2022, 2024, 2026];

  return (
    <div className="w-full flex flex-col space-y-4">
      {/* Legend */}
      <div className="flex flex-wrap items-center justify-between gap-3 text-xs font-mono text-muted bg-ink-950/80 p-3 rounded-xl border border-white/5">
        <span className="font-semibold text-paper">Lineage Transitions:</span>
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-amber shadow-[0_0_6px_#ffb000]" />
            <span>ADD / EXACT</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-teal shadow-[0_0_6px_#3fd0c9]" />
            <span>SUBSTANTIVE_EDIT</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-[#818cf8]" />
            <span>RENUMBER / SPLIT / MERGE</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-muted" />
            <span>COSMETIC</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-ember" />
            <span>DELETE</span>
          </div>
        </div>
      </div>

      {/* SVG Container with Horizontal Scroll for Narrow Screens */}
      <div className="w-full overflow-x-auto rounded-xl border border-white/10 bg-ink-950 p-4 shadow-inner relative">
        <svg
          viewBox={`0 0 ${chartWidth} ${chartHeight}`}
          className="w-full min-w-[760px] h-auto select-none"
        >
          {/* Year Grid Lines & Axis Ticks */}
          {years.map((y) => {
            const yrTime = new Date(`${y}-01-01T00:00:00Z`).getTime();
            const x = timeToX(yrTime);
            return (
              <g key={y} className="text-muted/40">
                <line
                  x1={x}
                  y1={30}
                  x2={x}
                  y2={chartHeight - 30}
                  stroke="currentColor"
                  strokeWidth="1"
                  strokeDasharray="3 3"
                />
                <text
                  x={x}
                  y={chartHeight - 12}
                  textAnchor="middle"
                  fill="#7a8599"
                  fontSize="11"
                  fontFamily="'JetBrains Mono', monospace"
                >
                  {y}
                </text>
              </g>
            );
          })}

          {/* Rows / Bars */}
          {versions.map((ver, idx) => {
            const vFrom = new Date(ver.clause.valid_from).getTime();
            const hasEnd = !!ver.clause.valid_to;
            const vTo = hasEnd ? new Date(ver.clause.valid_to!).getTime() : MAX_TIME;

            const xStart = timeToX(vFrom);
            const xEnd = hasEnd ? timeToX(vTo) : usableWidth + paddingLeft;
            const barWidth = Math.max(12, xEnd - xStart);
            const y = 45 + idx * rowHeight;

            const inbound = ver.inbound[0];
            const transitionInfo = getTransitionInfo(inbound?.transition_type);
            const isSelected = selectedIndex === idx;
            const isHovered = hoveredIndex === idx;
            const isActive = activeVersionIndex === idx;

            return (
              <g
                key={ver.clause.id}
                onClick={() => onSelectVersion(idx)}
                onMouseEnter={() => setHoveredIndex(idx)}
                onMouseLeave={() => setHoveredIndex(null)}
                className="cursor-pointer transition-all duration-150 group"
              >
                {/* Row Label (v1, v2...) */}
                <text
                  x={paddingLeft - 12}
                  y={y + 16}
                  textAnchor="end"
                  fill={isSelected ? '#ffb000' : '#7a8599'}
                  fontSize="11"
                  fontWeight={isSelected ? 'bold' : 'normal'}
                  fontFamily="'JetBrains Mono', monospace"
                >
                  v{idx + 1}
                </text>

                {/* Background lane highlight on hover */}
                {isHovered && (
                  <rect
                    x={paddingLeft - 40}
                    y={y - 2}
                    width={usableWidth + 70}
                    height={rowHeight - 6}
                    fill="rgba(255, 255, 255, 0.03)"
                    rx="4"
                  />
                )}

                {/* Main Version Gantt Bar */}
                <rect
                  x={xStart}
                  y={y}
                  width={hasEnd ? barWidth : barWidth - 10}
                  height={22}
                  rx="4"
                  fill={transitionInfo.color}
                  fillOpacity={isSelected ? 0.95 : isActive ? 0.8 : 0.45}
                  stroke={isSelected ? '#ffffff' : transitionInfo.color}
                  strokeWidth={isSelected ? 2 : 1}
                  className="transition-all duration-150"
                />

                {/* Arrow cap for open-ended active versions (valid_to is NULL) */}
                {!hasEnd && (
                  <path
                    d={`M ${xEnd - 12} ${y} L ${xEnd} ${y + 11} L ${xEnd - 12} ${y + 22} Z`}
                    fill={transitionInfo.color}
                    fillOpacity={isSelected ? 0.95 : 0.8}
                  />
                )}

                {/* Bar text label */}
                <text
                  x={xStart + 8}
                  y={y + 15}
                  fill="#07090d"
                  fontSize="10"
                  fontWeight="bold"
                  fontFamily="'JetBrains Mono', monospace"
                  pointerEvents="none"
                >
                  {inbound ? inbound.transition_type : 'INITIAL'} {!hasEnd ? '(in force)' : ''}
                </text>
              </g>
            );
          })}

          {/* Amber Playhead (Tied to global as_of) */}
          <g className="pointer-events-none">
            {/* Playhead vertical line */}
            <line
              x1={playheadX}
              y1={25}
              x2={playheadX}
              y2={chartHeight - 30}
              stroke="#ffb000"
              strokeWidth="2"
              strokeDasharray="4 2"
              className="drop-shadow-[0_0_6px_rgba(255,176,0,0.8)]"
            />
            {/* Top pointer cap */}
            <circle cx={playheadX} cy={24} r="4" fill="#ffb000" />

            {/* Playhead date tag */}
            <rect
              x={playheadX - 42}
              y={6}
              width="84"
              height="16"
              rx="3"
              fill="#ffb000"
            />
            <text
              x={playheadX}
              y={18}
              textAnchor="middle"
              fill="#07090d"
              fontSize="10"
              fontWeight="bold"
              fontFamily="'JetBrains Mono', monospace"
            >
              {asOf}
            </text>

            {/* Status indicator beside playhead if no version in force */}
            {activeVersionIndex === null && (
              <text
                x={playheadX + 8}
                y={60}
                fill="#ff5d3a"
                fontSize="11"
                fontFamily="'JetBrains Mono', monospace"
                fontWeight="bold"
              >
                no version in force on this date
              </text>
            )}
          </g>

          {/* Tooltip on Hover */}
          {hoveredIndex !== null && (
            <g
              transform={`translate(${Math.min(
                chartWidth - 240,
                Math.max(20, timeToX(new Date(versions[hoveredIndex].clause.valid_from).getTime()) - 20)
              )}, ${Math.max(30, 45 + hoveredIndex * rowHeight - 65)})`}
              className="pointer-events-none"
            >
              <rect
                width="220"
                height="64"
                rx="6"
                fill="#121824"
                stroke="#ffb000"
                strokeWidth="1"
                className="drop-shadow-lg"
              />
              <text x="10" y="16" fill="#ffb000" fontSize="11" fontWeight="bold" fontFamily="'JetBrains Mono', monospace">
                Version {hoveredIndex + 1}: {versions[hoveredIndex].inbound[0]?.transition_type || 'initial version'}
              </text>
              <text x="10" y="32" fill="#d8cfbb" fontSize="10" fontFamily="'JetBrains Mono', monospace">
                {formatDateISO(versions[hoveredIndex].clause.valid_from)} → {versions[hoveredIndex].clause.valid_to ? formatDateISO(versions[hoveredIndex].clause.valid_to) : 'present'}
              </text>
              <text x="10" y="48" fill="#7a8599" fontSize="10" fontFamily="'JetBrains Mono', monospace">
                Commit: {versions[hoveredIndex].inbound[0]?.commit_sha.slice(0, 10) || 'base'} ({Math.round((versions[hoveredIndex].inbound[0]?.confidence_score || 1) * 100)}% conf)
              </text>
            </g>
          )}
        </svg>
      </div>
    </div>
  );
};
