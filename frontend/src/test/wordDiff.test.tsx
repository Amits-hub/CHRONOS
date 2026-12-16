import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { VersionDiff } from '../components/VersionDiff';
import { TimelineVersionOut } from '../api/types';

describe('word-diff rendering', () => {
  const version1: TimelineVersionOut = {
    clause: {
      id: 'c1',
      clause_key: '01:12.1:a::1',
      title: '01',
      section_number: '12.1',
      reconstructed_path: 'a',
      normalized_text: 'The Federal Register shall be published daily in paper format.',
      text_hash: 'hash1',
      valid_from: '2015-12-18',
      valid_to: '2022-05-04',
      is_active: false,
    },
    inbound: [],
    outbound: [],
  };

  const version2: TimelineVersionOut = {
    clause: {
      id: 'c2',
      clause_key: '01:12.1:a::1',
      title: '01',
      section_number: '12.1',
      reconstructed_path: 'a',
      normalized_text: 'The Federal Register shall be published daily in online electronic format.',
      text_hash: 'hash2',
      valid_from: '2022-05-04',
      valid_to: null,
      is_active: true,
    },
    inbound: [
      {
        transition_type: 'SUBSTANTIVE_EDIT',
        commit_sha: 'abcdef1234567890',
        confidence_score: 0.95,
        source_clause_id: 'c1',
        target_clause_id: 'c2',
      },
    ],
    outbound: [],
  };

  it('renders added and removed text tags between differing versions', () => {
    const onSelectA = vi.fn();
    const onSelectB = vi.fn();

    const { container } = render(
      <VersionDiff
        versions={[version1, version2]}
        indexA={0}
        indexB={1}
        onSelectA={onSelectA}
        onSelectB={onSelectB}
      />
    );

    const insEl = container.querySelector('ins');
    const delEl = container.querySelector('del');

    expect(insEl).not.toBeNull();
    expect(delEl).not.toBeNull();
    expect(insEl?.textContent).toContain('online');
    expect(delEl?.textContent).toContain('paper');
  });

  it('renders identical-text notice when versions have identical text', () => {
    const onSelectA = vi.fn();
    const onSelectB = vi.fn();

    // Comparing version 1 with itself
    render(
      <VersionDiff
        versions={[version1, version2]}
        indexA={0}
        indexB={0}
        onSelectA={onSelectA}
        onSelectB={onSelectB}
      />
    );

    expect(
      screen.getByText(/No textual change between Version 1 and Version 1 \(COSMETIC or EXACT\)/i)
    ).toBeInTheDocument();
  });
});
