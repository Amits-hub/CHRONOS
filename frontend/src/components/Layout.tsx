import React from 'react';
import { Outlet } from 'react-router-dom';
import { TopBar } from './TopBar';

export const Layout: React.FC = () => {
  return (
    <div className="min-h-screen bg-ink-950 text-paper flex flex-col relative selection:bg-amber selection:text-ink-950 font-sans">
      {/* 4% noise film-grain overlay */}
      <div className="grain-overlay" />

      {/* Subtle hairline background grid */}
      <div className="absolute inset-0 hairline-grid pointer-events-none opacity-40 z-0" />

      {/* Radial glow background at top */}
      <div className="absolute top-0 left-0 right-0 h-96 amber-glow-radial pointer-events-none z-0" />

      {/* Sticky TopBar */}
      <TopBar />

      {/* Main Content Area */}
      <main className="flex-1 flex flex-col relative z-10">
        <Outlet />
      </main>

      {/* Minimal Footer */}
      <footer className="border-t border-white/5 py-4 px-6 text-center text-xs text-muted/60 relative z-10">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-2">
          <span>CHRONOS — Bitemporal Legal Retrieval Engine</span>
          <span>Point-in-time eCFR Title 01 § 12.1</span>
        </div>
      </footer>
    </div>
  );
};
