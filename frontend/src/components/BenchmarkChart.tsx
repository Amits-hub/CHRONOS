import React, { useState } from 'react';
import { motion } from 'framer-motion';

interface MethodConfig {
  id: string;
  label: string;
  color: string;
}

interface BenchmarkCaseData {
  case_id: string;
  as_of: string;
  query: string;
  [key: string]: unknown;
}

interface BenchmarkChartProps {
  title: string;
  subtitle: string;
  metricKeyPart: string; // e.g. "leakage_rate" or "hit_at_k" or "reciprocal_rank"
  cases: BenchmarkCaseData[];
  methodsSummary?: Record<string, Record<string, unknown>>;
  summary?: Record<string, unknown>;
  methods: MethodConfig[];
}

export const BenchmarkChart: React.FC<BenchmarkChartProps> = ({
  title,
  subtitle,
  metricKeyPart,
  cases,
  methodsSummary,
  summary = {},
  methods,
}) => {
  const [hoveredBar, setHoveredBar] = useState<{
    groupLabel: string;
    methodLabel: string;
    val: number | null;
    query?: string;
    asOf?: string;
    x: number;
    y: number;
  } | null>(null);

  interface ChartGroup {
    id: string;
    label: string;
    query?: string;
    as_of?: string;
    isAggregate?: boolean;
    rawValues: (number | null)[];
    values: number[];
  }

  // Group definitions: Cases + Aggregate
  const groups: ChartGroup[] = [
    ...cases.map((c) => {
      const rawValues = methods.map((m) => {
        const results = c.results as Record<string, Record<string, unknown>> | undefined;
        if (results && results[m.id]) {
          const val = results[m.id][metricKeyPart];
          if (val === null) return null;
          if (typeof val === 'number') return val;
        }
        const direct = c[`${m.id}_${metricKeyPart}`];
        if (typeof direct === 'number') return direct;
        if (metricKeyPart === 'leakage_rate' && typeof c[`${m.id}_hallucination_rate`] === 'number') {
          return c[`${m.id}_hallucination_rate`] as number;
        }
        return null;
      });

      return {
        id: c.case_id,
        label: c.case_id.replace(/^(pre_|post_|gen_)/, '').replace(/_/g, ' '),
        query: c.query,
        as_of: c.as_of,
        isAggregate: false,
        rawValues,
        values: rawValues.map((v) => (v === null ? 0 : v)),
      };
    }),
    {
      id: 'aggregate_summary',
      label: 'AGGREGATE AVG',
      isAggregate: true,
      rawValues: methods.map((m) => {
        if (methodsSummary && methodsSummary[m.id]) {
          const val = methodsSummary[m.id][`avg_${metricKeyPart}`];
          if (val === null) return null;
          if (typeof val === 'number') return val;
        }
        const flatKey = `${m.id}_avg_${metricKeyPart}`;
        const flatVal = summary[flatKey];
        if (typeof flatVal === 'number') return flatVal;
        if (metricKeyPart === 'leakage_rate' && typeof summary[`${m.id}_avg_hallucination_rate`] === 'number') {
          return summary[`${m.id}_avg_hallucination_rate`] as number;
        }
        return null;
      }),
      values: [],
    },
  ];

  // Set values for aggregate group
  const aggGroup = groups[groups.length - 1];
  aggGroup.values = aggGroup.rawValues.map((v) => (v === null ? 0 : v));

  const chartWidth = 780;
  const chartHeight = 280;
  const paddingLeft = 50;
  const paddingRight = 20;
  const paddingTop = 40;
  const paddingBottom = 110;
  const usableWidth = chartWidth - paddingLeft - paddingRight;
  const usableHeight = chartHeight - paddingTop - paddingBottom;

  const groupWidth = usableWidth / groups.length;
  const barWidth = Math.max(8, Math.min(22, (groupWidth - 14) / methods.length));

  const yTicks = [0, 0.25, 0.5, 0.75, 1.0];

  return (
    <div className="w-full bg-ink-900/60 border border-white/10 rounded-2xl p-6 backdrop-blur-sm space-y-4">
      {/* Title & Legend */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/5 pb-3">
        <div>
          <h3 className="font-serif text-lg sm:text-xl font-bold text-paper">{title}</h3>
          <p className="text-xs text-muted">{subtitle}</p>
        </div>
        <div className="flex items-center gap-3 text-xs font-mono">
          {methods.map((m) => (
            <div key={m.id} className="flex items-center gap-1.5">
              <span
                className="w-3 h-3 rounded-sm shadow-sm"
                style={{ backgroundColor: m.color }}
              />
              <span className={m.id === 'chronos' ? 'text-amber font-semibold' : 'text-muted'}>
                {m.label}
              </span>
            </div>
          ))}
        </div>
      </div>

      {/* SVG Grouped Bar Chart */}
      <div className="w-full overflow-x-auto relative">
        <svg
          viewBox={`0 0 ${chartWidth} ${chartHeight}`}
          className="w-full min-w-[680px] h-auto select-none"
        >
          {/* Y Axis Grid lines & Ticks */}
          {yTicks.map((tick) => {
            const y = paddingTop + (1 - tick) * usableHeight;
            return (
              <g key={tick}>
                <line
                  x1={paddingLeft}
                  y1={y}
                  x2={chartWidth - paddingRight}
                  y2={y}
                  stroke="rgba(255, 255, 255, 0.08)"
                  strokeWidth="1"
                  strokeDasharray="2 2"
                />
                <text
                  x={paddingLeft - 8}
                  y={y + 4}
                  textAnchor="end"
                  fill="#7a8599"
                  fontSize="10"
                  fontFamily="'JetBrains Mono', monospace"
                >
                  {Math.round(tick * 100)}%
                </text>
              </g>
            );
          })}

          {/* Groups & Bars */}
          {groups.map((grp, gIdx) => {
            const groupCenterX = paddingLeft + gIdx * groupWidth + groupWidth / 2;
            const totalBarsWidth = methods.length * barWidth + (methods.length - 1) * 2;
            const startX = groupCenterX - totalBarsWidth / 2;

            return (
              <g key={grp.id}>
                {/* Aggregate divider line */}
                {grp.isAggregate && (
                  <line
                    x1={paddingLeft + gIdx * groupWidth - 6}
                    y1={paddingTop - 10}
                    x2={paddingLeft + gIdx * groupWidth - 6}
                    y2={chartHeight - paddingBottom + 10}
                    stroke="rgba(255, 176, 0, 0.3)"
                    strokeWidth="1.5"
                    strokeDasharray="4 2"
                  />
                )}

                {/* Bars in Group */}
                {methods.map((m, mIdx) => {
                  const val = grp.values[mIdx];
                  const rawVal = grp.rawValues[mIdx];
                  const barH = Math.max(val > 0 ? 3 : 0, val * usableHeight);
                  const barX = startX + mIdx * (barWidth + 2);
                  const barY = paddingTop + usableHeight - barH;

                  return (
                    <g
                      key={m.id}
                      onMouseEnter={(e) => {
                        const rect = (e.target as SVGElement).getBoundingClientRect();
                        setHoveredBar({
                          groupLabel: grp.label,
                          methodLabel: m.label,
                          val: rawVal,
                          query: grp.query,
                          asOf: grp.as_of,
                          x: rect.left,
                          y: rect.top,
                        });
                      }}
                      onMouseLeave={() => setHoveredBar(null)}
                      className="cursor-pointer"
                    >
                      {/* Animated Bar */}
                      <motion.rect
                        initial={{ height: 0, y: paddingTop + usableHeight }}
                        animate={{ height: barH, y: barY }}
                        transition={{ duration: 0.5, ease: 'easeOut', delay: gIdx * 0.05 }}
                        x={barX}
                        width={barWidth}
                        rx="3"
                        fill={m.color}
                        fillOpacity={m.id === 'chronos' ? 0.95 : 0.65}
                        stroke={m.color}
                        strokeWidth="1"
                        className="hover:brightness-125 transition-all"
                      />

                      {/* Bar value label if bar is tall enough */}
                      {barH > 18 && (
                        <text
                          x={barX + barWidth / 2}
                          y={barY + 12}
                          textAnchor="middle"
                          fill="#07090d"
                          fontSize="9"
                          fontWeight="bold"
                          fontFamily="'JetBrains Mono', monospace"
                          pointerEvents="none"
                        >
                          {(val * 100).toFixed(0)}%
                        </text>
                      )}
                    </g>
                  );
                })}

                {/* Group X Axis Label — rotated 45° so 26 case labels don't collide */}
                <text
                  x={groupCenterX}
                  y={chartHeight - paddingBottom + 12}
                  textAnchor="end"
                  transform={`rotate(-45 ${groupCenterX} ${chartHeight - paddingBottom + 12})`}
                  fill={grp.isAggregate ? '#ffb000' : '#d8cfbb'}
                  fontSize={grp.isAggregate ? '9' : '8'}
                  fontWeight={grp.isAggregate ? 'bold' : 'normal'}
                  fontFamily="'JetBrains Mono', monospace"
                >
                  <title>
                    {grp.label}
                    {grp.as_of ? ` · ${grp.as_of}` : ''}
                  </title>
                  {grp.label.length > 16 ? grp.label.slice(0, 15) + '…' : grp.label}
                </text>
              </g>
            );
          })}
        </svg>

        {/* Hover Tooltip */}
        {hoveredBar && (
          <div className="absolute top-2 right-4 bg-ink-950 border border-white/20 p-2.5 rounded-lg text-xs font-mono pointer-events-none shadow-xl space-y-1 z-30 max-w-xs">
            <div className="font-bold text-amber">{hoveredBar.groupLabel}</div>
            <div className="text-paper">
              {hoveredBar.methodLabel}:{' '}
              <strong className="text-white">
                {hoveredBar.val === null ? 'n/a' : hoveredBar.val}
              </strong>
              {hoveredBar.val !== null && ` (${(hoveredBar.val * 100).toFixed(1)}%)`}
            </div>
            {hoveredBar.asOf && (
              <div className="text-[11px] text-muted">as_of: {hoveredBar.asOf}</div>
            )}
            {hoveredBar.query && (
              <div className="text-[10px] text-paper-dim italic line-clamp-2">
                "{hoveredBar.query}"
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};