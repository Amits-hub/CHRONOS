import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { LeakageCounter } from '../components/LeakageCounter';
import { getTemporalTag } from '../utils/date';

describe('client-side leakage counter', () => {
  it('displays temporal leakage count and percentage for Standard RAG', () => {
    render(<LeakageCounter leakedCount={2} totalHits={5} isChronos={false} />);
    expect(screen.getByText(/Temporal leakage:/i)).toBeInTheDocument();
    expect(screen.getByText('2')).toBeInTheDocument();
    expect(screen.getByText(/of 5 \(40%\)/i)).toBeInTheDocument();
  });

  it('displays zero leaked badge for CHRONOS when in force', () => {
    render(<LeakageCounter leakedCount={0} totalHits={5} isChronos={true} />);
    expect(screen.getByText(/0 leaked — 100% in force on this date/i)).toBeInTheDocument();
  });

  it('correctly calculates leaked count from a clause list given as_of date', () => {
    const hits = [
      { id: '1', valid_from: '2015-01-01', valid_to: '2020-01-01' }, // expired on 2022-01-01
      { id: '2', valid_from: '2021-01-01', valid_to: null },         // valid on 2022-01-01
      { id: '3', valid_from: '2023-01-01', valid_to: null },         // future on 2022-01-01
    ];
    const asOf = '2022-01-01';

    const leaked = hits.filter((h) => {
      const tag = getTemporalTag(h.valid_from, h.valid_to, asOf);
      return tag === 'EXPIRED' || tag === 'FUTURE';
    });

    expect(leaked.length).toBe(2);
    expect(leaked.map((h) => h.id)).toEqual(['1', '3']);
  });
});
