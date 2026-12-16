import React, { useEffect, useState } from 'react';
import { Cpu, AlertTriangle } from 'lucide-react';
import { api } from '../api/client';
import { useChronosStore } from '../store/useChronosStore';
import type { LLMStatusResponse } from '../api/types';

export const LlmStatusBadge: React.FC = () => {
  const use_mock = useChronosStore((s) => s.use_mock);
  const [status, setStatus] = useState<LLMStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;

    const check = async () => {
      try {
        const res = await api.getLlmStatus(undefined, use_mock);
        if (!cancelled) {
          setStatus(res);
          setLoading(false);
        }
      } catch {
        if (!cancelled) {
          setStatus({
            provider: 'unknown',
            model: 'unknown',
            reachable: false,
            error: 'Backend unreachable',
          });
          setLoading(false);
        }
      }
    };

    check();
    const interval = setInterval(check, 30000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [use_mock]);

  if (loading) {
    return (
      <div className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-ink-800 border border-white/5 text-muted text-xs font-mono">
        <Cpu className="w-3 h-3 animate-pulse" />
        <span>LLM…</span>
      </div>
    );
  }

  if (!status || !status.reachable) {
    return (
      <div
        title={status?.error ?? 'LLM provider unreachable'}
        className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-ember/15 border border-ember/40 text-ember text-xs font-mono"
      >
        <AlertTriangle className="w-3 h-3" />
        <span>LLM Offline</span>
      </div>
    );
  }

  const ping = status.ping_latency_ms;
  return (
    <div
      title={`${status.provider} · ${status.model}${
        status.cache_path ? ` · cache: ${status.cache_path}` : ''
      }`}
      className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-teal/10 border border-teal/25 text-teal text-xs font-mono"
    >
      <span className="relative flex h-2 w-2">
        <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-teal opacity-75"></span>
        <span className="relative inline-flex rounded-full h-2 w-2 bg-teal"></span>
      </span>
      <span className="capitalize">{status.provider}</span>
      <span className="text-teal/70">·</span>
      <span>{status.model}</span>
      {ping != null && (
        <>
          <span className="text-teal/70">·</span>
          <span>{ping.toFixed(0)}ms</span>
        </>
      )}
    </div>
  );
};