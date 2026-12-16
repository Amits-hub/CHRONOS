import React, { useEffect } from 'react';
import { BrowserRouter, Routes, Route, useSearchParams } from 'react-router-dom';
import { Layout } from './components/Layout';
import { ProofPage } from './pages/ProofPage';
import { TimelinePage } from './pages/TimelinePage';
import { BenchmarkPage } from './pages/BenchmarkPage';
import { SystemPage } from './pages/SystemPage';
import { useChronosStore } from './store/useChronosStore';

const AppRoutes: React.FC = () => {
  const [searchParams] = useSearchParams();
  const syncFromUrl = useChronosStore((s) => s.syncFromUrl);

  useEffect(() => {
    syncFromUrl(searchParams);
  }, [searchParams, syncFromUrl]);

  return (
    <Routes>
      <Route path="/" element={<Layout />}>
        <Route index element={<ProofPage />} />
        <Route path="proof" element={<ProofPage />} />
        <Route path="timeline" element={<TimelinePage />} />
        <Route path="benchmark" element={<BenchmarkPage />} />
        <Route path="system" element={<SystemPage />} />
        <Route path="*" element={<ProofPage />} />
      </Route>
    </Routes>
  );
};

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
};

export default App;
