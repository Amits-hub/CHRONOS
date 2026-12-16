import React, { useState } from 'react';
import { GitBranch, Cog, Database, Filter, Server, Monitor } from 'lucide-react';

interface Stage {
  id: string;
  name: string;
  sub: string;
  desc: string;
  icon: React.ReactNode;
}

const STAGES: Stage[] = [
  {
    id: 'git',
    name: 'Git Corpus',
    sub: 'Release Commits',
    desc: 'Iterates reverse historical release tags from versioned eCFR git repository',
    icon: <GitBranch className="w-5 h-5 text-paper" />,
  },
  {
    id: 'ingest',
    name: 'Ingest Engine',
    sub: 'Parser & Lineage',
    desc: 'Chunks markdown clauses, extracts stable keys, and computes transition edges',
    icon: <Cog className="w-5 h-5 text-amber" />,
  },
  {
    id: 'db',
    name: 'Postgres Store',
    sub: 'pgvector bitemporal',
    desc: 'Stores valid_from, valid_to half-open intervals and 384-d vector embeddings',
    icon: <Database className="w-5 h-5 text-teal" />,
  },
  {
    id: 'filter',
    name: 'Temporal Filter',
    sub: 'valid_from <= as_of',
    desc: 'Deterministic SQL validity filtering applied strictly prior to vector ranking',
    icon: <Filter className="w-5 h-5 text-amber" />,
  },
  {
    id: 'api',
    name: 'FastAPI Service',
    sub: 'REST Engine',
    desc: 'Single-process Python query service exposing point-in-time search endpoints',
    icon: <Server className="w-5 h-5 text-paper" />,
  },
  {
    id: 'ui',
    name: 'CHRONOS UI',
    sub: 'Audit & Scrubber',
    desc: 'Client-side verification, interactive timeline scrubber, and proof interface',
    icon: <Monitor className="w-5 h-5 text-teal" />,
  },
];

export const PipelineDiagram: React.FC = () => {
  const [activeStage, setActiveStage] = useState<Stage | null>(null);

  const totalWidth = 920;
  const height = 150;
  const nodeWidth = 120;
  const nodeHeight = 65;
  const stepX = (totalWidth - nodeWidth) / (STAGES.length - 1);

  return (
    <div className="w-full bg-ink-900/60 border border-white/10 rounded-2xl p-6 backdrop-blur-sm space-y-4">
      <div className="flex items-center justify-between border-b border-white/5 pb-3">
        <div>
          <span className="font-mono text-xs text-amber uppercase tracking-wider">
            Architecture Pipeline
          </span>
          <h3 className="font-serif text-xl font-bold text-paper">
            End-to-End Bitemporal Dataflow
          </h3>
        </div>
        <span className="text-xs font-mono text-muted hidden sm:inline">
          Hover stage for details
        </span>
      </div>

      {/* SVG Pipeline Canvas */}
      <div className="w-full overflow-x-auto relative">
        <svg
          viewBox={`0 0 ${totalWidth} ${height}`}
          className="w-full min-w-[780px] h-auto select-none"
        >
          {/* Animated Flow Lines Between Stages */}
          {STAGES.slice(0, STAGES.length - 1).map((_, i) => {
            const x1 = i * stepX + nodeWidth;
            const y1 = height / 2;
            const x2 = (i + 1) * stepX;
            const y2 = height / 2;

            return (
              <g key={`edge-${i}`}>
                {/* Background base edge */}
                <line
                  x1={x1}
                  y1={y1}
                  x2={x2}
                  y2={y2}
                  stroke="rgba(255, 255, 255, 0.12)"
                  strokeWidth="2"
                />

                {/* Animated dash line for data flow */}
                <line
                  x1={x1}
                  y1={y1}
                  x2={x2}
                  y2={y2}
                  stroke="#ffb000"
                  strokeWidth="2"
                  strokeDasharray="4 6"
                  className="animate-[dash_1.5s_linear_infinite]"
                  opacity="0.85"
                />

                {/* Flow indicator arrow */}
                <polygon
                  points={`${x2 - 4},${y2 - 3} ${x2},${y2} ${x2 - 4},${y2 + 3}`}
                  fill="#ffb000"
                />
              </g>
            );
          })}

          {/* Pipeline Nodes */}
          {STAGES.map((stage, i) => {
            const x = i * stepX;
            const y = height / 2 - nodeHeight / 2;
            const isHovered = activeStage?.id === stage.id;

            return (
              <g
                key={stage.id}
                onMouseEnter={() => setActiveStage(stage)}
                onMouseLeave={() => setActiveStage(null)}
                tabIndex={0}
                onFocus={() => setActiveStage(stage)}
                onBlur={() => setActiveStage(null)}
                className="cursor-pointer focus:outline-none"
              >
                {/* Node Box */}
                <rect
                  x={x}
                  y={y}
                  width={nodeWidth}
                  height={nodeHeight}
                  rx="8"
                  fill="#0b0f16"
                  stroke={isHovered ? '#ffb000' : 'rgba(255, 255, 255, 0.12)'}
                  strokeWidth={isHovered ? 2 : 1}
                  className="transition-colors duration-150"
                />

                {/* Stage Name */}
                <text
                  x={x + nodeWidth / 2}
                  y={y + 26}
                  textAnchor="middle"
                  fill={isHovered ? '#ffb000' : '#f3ecdd'}
                  fontSize="11.5"
                  fontWeight="bold"
                  fontFamily="'Newsreader', Georgia, serif"
                >
                  {stage.name}
                </text>

                {/* Subtitle */}
                <text
                  x={x + nodeWidth / 2}
                  y={y + 44}
                  textAnchor="middle"
                  fill="#7a8599"
                  fontSize="9"
                  fontFamily="'JetBrains Mono', monospace"
                >
                  {stage.sub}
                </text>
              </g>
            );
          })}
        </svg>

        {/* Hover / Focus Details Bar */}
        <div className="mt-2 p-3 rounded-xl bg-ink-950 border border-white/5 min-h-[44px] flex items-center justify-between text-xs font-mono">
          {activeStage ? (
            <div className="flex items-center gap-2">
              <span className="text-amber font-semibold">{activeStage.name}:</span>
              <span className="text-paper-dim">{activeStage.desc}</span>
            </div>
          ) : (
            <span className="text-muted">
              Select or hover any pipeline stage above to view architectural responsibility.
            </span>
          )}
        </div>
      </div>
    </div>
  );
};
