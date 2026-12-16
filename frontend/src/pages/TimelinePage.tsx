import React, { useState, useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Search, History, AlertCircle, RefreshCw, FileText, CheckCircle2 } from 'lucide-react';
import { useChronosStore } from '../store/useChronosStore';
import { TimeScrubber } from '../components/TimeScrubber';
import { TimelineGantt } from '../components/TimelineGantt';
import { VersionDiff } from '../components/VersionDiff';
import { PageTransition } from '../components/PageTransition';
import { api, ApiError } from '../api/client';
import { TimelineResponse, TimelineVersionOut } from '../api/types';
import { formatDateHuman } from '../utils/date';


const PRESET_KEYS = ['01:12.1:a::1', '01:12.1:b::1', '01:12.1:c::1'];

export const TimelinePage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const {
    as_of,
    selected_clause_key,
    use_mock,
    setAsOf,
    setSelectedClauseKey,
  } = useChronosStore();

  const [inputKey, setInputKey] = useState(
    searchParams.get('clause_key') || selected_clause_key || '01:12.1:a::1'
  );
  const [activeKey, setActiveKey] = useState(inputKey);

  const [timeline, setTimeline] = useState<TimelineResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedVersionIndex, setSelectedVersionIndex] = useState<number>(0);
  const [diffIndexA, setDiffIndexA] = useState<number>(0);
  const [diffIndexB, setDiffIndexB] = useState<number>(0);

  const abortControllerRef = useRef<AbortController | null>(null);

  // Sync if URL search params change
  useEffect(() => {
    const urlKey = searchParams.get('clause_key');
    if (urlKey && urlKey !== activeKey) {
      setInputKey(urlKey);
      setActiveKey(urlKey);
      setSelectedClauseKey(urlKey);
    }
  }, [searchParams, activeKey, setSelectedClauseKey]);

  // Fetch timeline data
  const fetchTimeline = (key: string) => {
    if (!key.trim()) return;

    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    abortControllerRef.current = new AbortController();
    const signal = abortControllerRef.current.signal;

    setLoading(true);
    setError(null);

    api
      .getTimeline(key, signal, use_mock)
      .then((res) => {
        if (!signal.aborted) {
          setTimeline(res);
          setLoading(false);
          if (res.versions.length > 0) {
            const lastIdx = res.versions.length - 1;
            setSelectedVersionIndex(lastIdx);
            setDiffIndexA(Math.max(0, lastIdx - 1));
            setDiffIndexB(lastIdx);
          }
        }
      })
      .catch((err) => {
        if (!signal.aborted) {
          setLoading(false);
          const msg =
            err instanceof ApiError ? err.detail : `No versions found for clause key "${key}"`;
          setError(msg);
        }
      });
  };

  useEffect(() => {
    fetchTimeline(activeKey);
  }, [activeKey, use_mock]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (inputKey.trim()) {
      setActiveKey(inputKey);
      setSelectedClauseKey(inputKey);
      setSearchParams({ clause_key: inputKey });
    }
  };

  const handleSelectPreset = (key: string) => {
    setInputKey(key);
    setActiveKey(key);
    setSelectedClauseKey(key);
    setSearchParams({ clause_key: key });
  };

  const selectedVersion: TimelineVersionOut | undefined =
    timeline?.versions[selectedVersionIndex];

  return (
    <PageTransition>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 md:py-12 flex flex-col space-y-10">
        {/* Header */}
        <div className="flex flex-col space-y-2 border-b border-white/5 pb-6">
          <div className="flex items-center gap-2 text-xs font-mono text-amber">
            <History className="w-4 h-4 text-amber" />
            <span className="uppercase tracking-wider">Evolutionary Lineage</span>
          </div>
          <h1 className="font-serif text-3xl sm:text-5xl font-bold text-paper">
            Clause Timeline & Version Diff
          </h1>
          <p className="text-muted text-sm sm:text-base max-w-3xl">
            Inspect the complete historical lifecycle of any regulatory clause, examine valid-time intervals, and audit semantic text diffs across commits.
          </p>
        </div>

        {/* Global Time Scrubber */}
        <div className="w-full bg-ink-900/70 border border-white/10 rounded-2xl p-6 sm:p-8 backdrop-blur-md shadow-2xl relative overflow-hidden">
          <div className="text-xs font-mono text-muted mb-2 flex items-center justify-between">
            <span className="text-paper font-semibold">Global Point-in-time playhead:</span>
            <span>Affects timeline playhead live</span>
          </div>
          <TimeScrubber asOf={as_of} onDateChange={setAsOf} />
        </div>

        {/* Clause Key Input & Presets */}
        <div className="flex flex-col space-y-3">
          <form onSubmit={handleSubmit} className="flex gap-2">
            <div className="relative flex-1">
              <Search className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-muted" />
              <input
                type="text"
                value={inputKey}
                onChange={(e) => setInputKey(e.target.value)}
                placeholder="Enter clause key (e.g. 01:12.1:a::1)..."
                className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-ink-900 border border-white/10 text-paper font-mono text-sm focus:outline-none focus:border-amber/60 focus:ring-1 focus:ring-amber/40 transition-colors"
              />
            </div>
            <button
              type="submit"
              className="px-5 py-2.5 rounded-xl bg-amber text-ink-950 font-semibold text-sm hover:bg-amber/90 transition-colors font-sans"
            >
              Load Timeline
            </button>
          </form>

          {/* Preset Buttons */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-mono text-muted mr-1">Presets:</span>
            {PRESET_KEYS.map((k) => (
              <button
                key={k}
                onClick={() => handleSelectPreset(k)}
                className={`text-xs px-3 py-1 rounded-lg border font-mono transition-colors ${
                  activeKey === k
                    ? 'bg-amber/20 border-amber text-amber font-medium'
                    : 'bg-ink-900 border-white/10 text-muted hover:text-paper hover:border-white/30'
                }`}
              >
                {k}
              </button>
            ))}
          </div>
        </div>

        {/* Error State */}
        {error && (
          <div className="p-4 rounded-xl bg-ember/15 border border-ember/30 text-ember flex items-center justify-between gap-4">
            <div className="flex items-center gap-2">
              <AlertCircle className="w-5 h-5 flex-shrink-0" />
              <span className="text-xs sm:text-sm font-mono">{error}</span>
            </div>
            <button
              onClick={() => fetchTimeline(activeKey)}
              className="px-3 py-1 bg-ink-800 text-paper rounded text-xs font-medium hover:bg-ink-700 transition-colors flex items-center gap-1"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Retry</span>
            </button>
          </div>
        )}

        {/* Main Timeline Section */}
        {loading ? (
          <div className="w-full h-72 rounded-2xl bg-ink-900/60 border border-white/5 animate-pulse flex items-center justify-center text-muted font-mono text-sm">
            Loading clause history & lineage...
          </div>
        ) : timeline && timeline.versions.length > 0 ? (
          <div className="space-y-10">
            {/* Chart + Selected Version Detail Panel */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
              {/* Gantt Chart (spans 2 cols) */}
              <div className="lg:col-span-2 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono text-muted">
                    {timeline.version_count} versions recorded for <code className="text-amber">{timeline.clause_key}</code>
                  </span>
                  <span className="text-[11px] font-mono text-muted/70">
                    Click any bar to inspect text
                  </span>
                </div>

                <TimelineGantt
                  versions={timeline.versions}
                  asOf={as_of}
                  selectedIndex={selectedVersionIndex}
                  onSelectVersion={setSelectedVersionIndex}
                />
              </div>

              {/* Selected Version Detail Card */}
              {selectedVersion && (
                <div className="rounded-2xl p-6 clause-paper border-l-4 border-amber shadow-lg space-y-4">
                  <div className="flex items-center justify-between border-b border-black/10 pb-3">
                    <div className="flex items-center gap-2">
                      <span className="px-2.5 py-0.5 rounded text-xs font-mono font-bold bg-amber text-ink-950">
                        Version {selectedVersionIndex + 1}
                      </span>
                      {selectedVersion.clause.is_active && (
                        <span className="px-2 py-0.5 rounded text-[11px] font-mono bg-teal/20 text-teal-900 font-semibold flex items-center gap-1">
                          <CheckCircle2 className="w-3 h-3" /> In Force
                        </span>
                      )}
                    </div>
                    <span className="font-mono text-xs text-ink-800">
                      § {selectedVersion.clause.section_number} ({selectedVersion.clause.reconstructed_path})
                    </span>
                  </div>

                  {/* Clause Text with dropcap */}
                  <div className="relative pl-3 border-l-2 border-black/10">
                    <p className="font-serif text-base sm:text-lg leading-relaxed text-ink-950">
                      {selectedVersion.clause.normalized_text}
                    </p>
                  </div>

                  {/* Metadata fields */}
                  <div className="pt-3 border-t border-black/10 font-mono text-xs space-y-1.5 text-ink-800">
                    <div className="flex justify-between">
                      <span className="text-muted">Effective Start:</span>
                      <strong className="text-ink-950">
                        {formatDateHuman(selectedVersion.clause.valid_from)}
                      </strong>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted">Effective End:</span>
                      <strong className="text-ink-950">
                        {selectedVersion.clause.valid_to
                          ? formatDateHuman(selectedVersion.clause.valid_to)
                          : 'Open-ended (Present)'}
                      </strong>
                    </div>
                    {selectedVersion.inbound[0] && (
                      <>
                        <div className="flex justify-between">
                          <span className="text-muted">Inbound Transition:</span>
                          <strong className="text-teal-800">
                            {selectedVersion.inbound[0].transition_type}
                          </strong>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-muted">Commit SHA:</span>
                          <code className="text-ink-950">
                            {selectedVersion.inbound[0].commit_sha.slice(0, 10)}
                          </code>
                        </div>
                      </>
                    )}
                    <div className="flex justify-between">
                      <span className="text-muted">Text Hash:</span>
                      <span className="text-ink-700">
                        {selectedVersion.clause.text_hash ? selectedVersion.clause.text_hash.slice(0, 14) : '—'}
                      </span>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Version Diff Section */}
            <VersionDiff
              versions={timeline.versions}
              indexA={diffIndexA}
              indexB={diffIndexB}
              onSelectA={setDiffIndexA}
              onSelectB={setDiffIndexB}
            />
          </div>
        ) : (
          <div className="p-12 text-center border border-dashed border-white/10 rounded-2xl space-y-3 text-muted">
            <FileText className="w-10 h-10 mx-auto opacity-40 text-amber" />
            <h3 className="font-serif text-lg text-paper">No versions found</h3>
            <p className="text-xs font-mono">
              Try selecting one of the preset keys above: <code className="text-amber">01:12.1:a::1</code>
            </p>
          </div>
        )}
      </div>
    </PageTransition>
  );
};
