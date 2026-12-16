import React, { useEffect } from 'react';
import { NavLink } from 'react-router-dom';
import { clsx } from 'clsx';
import { Database, AlertTriangle, Sparkles } from 'lucide-react';
import { useChronosStore } from '../store/useChronosStore';
import { api } from '../api/client';
import { LlmStatusBadge } from './LlmStatusBadge';

export const TopBar: React.FC = () => {
  const {
    use_mock,
    setUseMock,
    backend_healthy,
    server_clause_count,
    setBackendHealthy,
  } = useChronosStore();

  useEffect(() => {
    let cancelled = false;
    const check = async () => {
      try {
        const res = await api.getHealth(undefined, false);
        if (!cancelled) {
          setBackendHealthy(res.status === 'ok' && res.database === 'up', res.clause_count);
        }
      } catch {
        if (!cancelled) {
          setBackendHealthy(false);
        }
      }
    };

    check();
    const interval = setInterval(check, 10000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [setBackendHealthy]);

  const navLinks = [
    { to: '/', label: 'Proof', end: true },
    { to: '/timeline', label: 'Timeline' },
    { to: '/benchmark', label: 'Benchmark' },
    { to: '/system', label: 'System' },
  ];

  return (
    <header className="border-b border-white/10 bg-ink-950 sticky top-0 z-50">
      {/* Mock Banner if backend unreachable and not already on mock */}
      {backend_healthy === false && !use_mock && (
        <div className="bg-amber/10 border-b border-amber/30 px-4 py-2 text-xs flex items-center justify-between text-amber">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-amber" />
            <span>
              Backend at <code className="font-mono">127.0.0.1:8000</code> is currently offline or starting.
            </span>
          </div>
          <button
            onClick={() => setUseMock(true)}
            className="px-2.5 py-1 bg-amber text-ink-950 font-medium rounded hover:bg-amber/90 transition-colors shadow-sm"
          >
            Switch to Mock Mode
          </button>
        </div>
      )}

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        {/* Brand & Wordmark */}
        <div className="flex items-center gap-4">
          <NavLink to="/" className="flex items-center gap-3 group">
            <div className="relative w-8 h-8 flex items-center justify-center">
              {/* Rotating Orbit/Clock Glyph */}
              <svg
                viewBox="0 0 32 32"
                className="w-8 h-8 text-amber animate-[spin_12s_linear_infinite]"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
              >
                <circle cx="16" cy="16" r="14" strokeDasharray="3 3" opacity="0.4" />
                <circle cx="16" cy="16" r="8" opacity="0.8" />
                <path d="M16 8v8l5 5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <div className="absolute inset-0 rounded-full bg-amber/10 blur-sm pointer-events-none" />
            </div>
            <div className="flex flex-col">
              <span className="font-serif tracking-widest text-xl font-bold text-paper group-hover:text-amber transition-colors">
                CHRONOS
              </span>
              <span className="text-[10px] text-muted font-sans hidden sm:inline">
                Ask the law as it stood on any day.
              </span>
            </div>
          </NavLink>
        </div>

        {/* Navigation Tabs */}
        <nav className="flex items-center space-x-1 sm:space-x-2">
          {navLinks.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              end={link.end}
              className={({ isActive }) =>
                clsx(
                  'px-3.5 py-1.5 text-xs sm:text-sm font-medium rounded-md transition-all duration-150',
                  isActive
                    ? 'bg-ink-800 text-amber shadow-sm border border-amber/30'
                    : 'text-muted hover:text-paper hover:bg-ink-900'
                )
              }
            >
              {link.label}
            </NavLink>
          ))}
        </nav>

        {/* Status indicator & Mock Badge */}
        <div className="flex items-center gap-3">
          <LlmStatusBadge />
          {use_mock ? (
            <button
              onClick={() => setUseMock(false)}
              title="Backend unreachable or mock mode enabled. Click to toggle."
              className="flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber/15 border border-amber/40 text-amber text-xs font-mono font-medium hover:bg-amber/25 transition-colors shadow-sm"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>MOCK DATA</span>
            </button>
          ) : backend_healthy === true ? (
            <div className="flex items-center gap-2 px-2.5 py-1 rounded-full bg-teal/10 border border-teal/20 text-teal text-xs font-mono">
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-teal opacity-75"></span>
                <span className="relative inline-flex rounded-full h-2 w-2 bg-teal"></span>
              </span>
              <span>
                PG Up {server_clause_count !== null ? `(${server_clause_count} clauses)` : ''}
              </span>
            </div>
          ) : backend_healthy === false ? (
            <button
              onClick={() => setUseMock(true)}
              title="Backend unreachable or mock mode enabled. Click to use mock fixtures."
              className="flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber/15 border border-amber/40 text-amber text-xs font-mono font-medium hover:bg-amber/25 transition-colors"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>MOCK DATA</span>
            </button>
          ) : (
            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-ink-800 border border-white/5 text-muted text-xs font-mono">
              <Database className="w-3 h-3 animate-pulse" />
              <span>Checking...</span>
            </div>
          )}

          {!use_mock && backend_healthy === true && (
            <button
              onClick={() => setUseMock(true)}
              title="Switch to mock mode"
              className="px-2 py-1 text-[11px] rounded border border-white/10 bg-ink-900 text-muted hover:text-paper hover:border-white/20 font-mono hidden md:inline"
            >
              Mock: OFF
            </button>
          )}
        </div>
      </div>
    </header>

  );
};
