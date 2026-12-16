import React, { useMemo } from 'react';
import { diffWords } from 'diff';
import { ArrowRight, GitCommit, Info } from 'lucide-react';
import { TimelineVersionOut } from '../api/types';
import { formatDateHuman } from '../utils/date';
import { getTransitionInfo } from './TimelineGantt';

interface VersionDiffProps {
  versions: TimelineVersionOut[];
  indexA: number;
  indexB: number;
  onSelectA: (idx: number) => void;
  onSelectB: (idx: number) => void;
}

export const VersionDiff: React.FC<VersionDiffProps> = ({
  versions,
  indexA,
  indexB,
  onSelectA,
  onSelectB,
}) => {
  const versionA = versions[indexA];
  const versionB = versions[indexB];

  const diffChunks = useMemo(() => {
    if (!versionA || !versionB) return [];
    return diffWords(versionA.clause.normalized_text, versionB.clause.normalized_text);
  }, [versionA, versionB]);

  const hasChanges = diffChunks.some((c) => c.added || c.removed);

  // Transition chain calculation between indexA and indexB
  const transitionChain = useMemo(() => {
    if (indexA === indexB) return [];
    const [start, end] = indexA < indexB ? [indexA, indexB] : [indexB, indexA];
    const chain = [];
    for (let i = start + 1; i <= end; i++) {
      const edge = versions[i].inbound[0];
      if (edge) {
        chain.push({
          step: `v${i} → v${i + 1}`,
          type: edge.transition_type,
          sha: edge.commit_sha,
          confidence: edge.confidence_score,
        });
      }
    }
    return chain;
  }, [versions, indexA, indexB]);

  if (!versionA || !versionB) return null;

  return (
    <div className="w-full bg-ink-900/60 border border-white/10 rounded-2xl p-6 sm:p-8 backdrop-blur-sm space-y-6">
      {/* Header & Version Selectors */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/5 pb-4">
        <div>
          <span className="font-mono text-xs text-amber uppercase tracking-wider">
            Semantic Text Comparison
          </span>
          <h3 className="font-serif text-2xl font-bold text-paper">
            Word-Level Version Diff
          </h3>
        </div>

        {/* Dropdown selectors */}
        <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
          <div className="flex items-center gap-1.5 bg-ink-950 px-3 py-1.5 rounded-lg border border-white/10">
            <span className="text-muted">Compare</span>
            <select
              value={indexA}
              onChange={(e) => onSelectA(Number(e.target.value))}
              aria-label="Select base version"
              className="bg-transparent text-paper font-semibold focus:outline-none cursor-pointer"
            >
              {versions.map((_, i) => (
                <option key={i} value={i} className="bg-ink-900 text-paper">
                  Version {i + 1} ({formatDateHuman(versions[i].clause.valid_from)})
                </option>
              ))}
            </select>
          </div>

          <ArrowRight className="w-4 h-4 text-muted" />

          <div className="flex items-center gap-1.5 bg-ink-950 px-3 py-1.5 rounded-lg border border-white/10">
            <span className="text-muted">with</span>
            <select
              value={indexB}
              onChange={(e) => onSelectB(Number(e.target.value))}
              aria-label="Select target version"
              className="bg-transparent text-amber font-semibold focus:outline-none cursor-pointer"
            >
              {versions.map((_, i) => (
                <option key={i} value={i} className="bg-ink-900 text-paper">
                  Version {i + 1} ({formatDateHuman(versions[i].clause.valid_from)})
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Transition Badges / Chain */}
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-xs font-mono text-muted">Lineage transition:</span>
        {transitionChain.length === 0 ? (
          <span className="px-2.5 py-0.5 rounded text-xs font-mono bg-white/5 text-muted border border-white/10">
            Comparing same version
          </span>
        ) : transitionChain.length === 1 ? (
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-lg bg-ink-950 border border-white/10 text-xs font-mono">
            <GitCommit className="w-3.5 h-3.5 text-teal" />
            <span className={getTransitionInfo(transitionChain[0].type).bgClass + ' px-2 py-0.5 rounded font-semibold'}>
              {transitionChain[0].type}
            </span>
            <span className="text-muted">
              commit <code className="text-amber">{transitionChain[0].sha.slice(0, 8)}</code> ({Math.round(transitionChain[0].confidence * 100)}% conf)
            </span>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            {transitionChain.map((c, idx) => (
              <React.Fragment key={idx}>
                <span className={`px-2 py-0.5 rounded text-xs font-mono font-medium ${getTransitionInfo(c.type).bgClass}`}>
                  {c.type}
                </span>
                {idx < transitionChain.length - 1 && (
                  <span className="text-muted text-xs font-mono">→</span>
                )}
              </React.Fragment>
            ))}
          </div>
        )}
      </div>

      {/* Word-Level Diff View Container */}
      <div className="rounded-xl p-6 bg-paper text-ink-950 shadow-inner font-serif text-base sm:text-lg leading-relaxed relative border-l-4 border-amber">
        {!hasChanges ? (
          <div className="flex items-center gap-2 text-muted font-sans text-sm py-4">
            <Info className="w-4 h-4 text-teal" />
            <span>No textual change between Version {indexA + 1} and Version {indexB + 1} (COSMETIC or EXACT).</span>
          </div>
        ) : (
          <div>
            <span className="font-sans font-bold text-xs uppercase tracking-wide text-amber-800 mr-2 select-none">
              § {versionB.clause.section_number} ({versionB.clause.reconstructed_path}):
            </span>
            {diffChunks.map((chunk, idx) => {
              if (chunk.added) {
                return (
                  <ins
                    key={idx}
                    className="bg-teal/20 text-teal-900 border-b-2 border-teal px-1 rounded-sm no-underline font-semibold"
                  >
                    {chunk.value}
                  </ins>
                );
              }
              if (chunk.removed) {
                return (
                  <del
                    key={idx}
                    className="bg-ember/20 text-ember-900 line-through decoration-ember decoration-1 px-1 rounded-sm opacity-80"
                  >
                    {chunk.value}
                  </del>
                );
              }
              return <span key={idx}>{chunk.value}</span>;
            })}
          </div>
        )}
      </div>

      {/* Legend below diff */}
      <div className="flex items-center gap-4 text-xs font-mono text-muted/80 pt-2">
        <div className="flex items-center gap-1.5">
          <span className="inline-block w-3 h-3 bg-teal/20 border-b-2 border-teal rounded-sm" />
          <span>Added text</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="inline-block w-3 h-3 bg-ember/20 line-through text-ember rounded-sm" />
          <span>Removed text</span>
        </div>
      </div>
    </div>
  );
};
