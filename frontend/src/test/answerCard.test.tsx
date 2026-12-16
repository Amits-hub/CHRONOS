import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { AnswerCard } from '../components/AnswerCard';
import { useChronosStore } from '../store/useChronosStore';

describe('AnswerCard (M3)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    // Reset the store to a deterministic state for each test.
    useChronosStore.setState({
      as_of: '2018-06-01',
      query: 'Copies of the daily Federal Register in paper or microfiche',
      top_k: 5,
      use_mock: false,
      answer_mode: 'chronos',
    });
  });

  it('starts collapsed and expands when header is clicked', () => {
    render(<AnswerCard />);
    expect(screen.queryByPlaceholderText(/Ask a question/i)).toBeNull();
    fireEvent.click(screen.getByText(/Ask this corpus/i));
    expect(screen.getByPlaceholderText(/Ask a question/i)).toBeInTheDocument();
    expect(screen.getByText(/chronos/i)).toBeInTheDocument();
    expect(screen.getByText(/unfiltered_prompted/i)).toBeInTheDocument();
  });

  it('calls POST /api/v1/answer with the right body and renders a cited answer', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        mode: 'chronos',
        as_of: '2018-06-01',
        question: 'Copies of the daily Federal Register in paper or microfiche',
        answer: 'Paper or microfiche copies are available.',
        citations: ['01:12.1:a::1'],
        abstained: false,
        parse_status: 'ok',
        parse_failures: 0,
        latency_ms: 4123.4,
        provider: 'ollama',
        model: 'llama3.2:3b',
        truncated: false,
        retrieved_clause_keys: ['01:12.1:a::1', '01:12.1:e::1'],
        citation_verification: [
          { clause_key: '01:12.1:a::1', verified: true },
        ],
      }),
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<AnswerCard />);
    fireEvent.click(screen.getByText(/Ask this corpus/i));
    fireEvent.click(screen.getByRole('button', { name: /^Ask$/i }));

    await waitFor(() => {
      expect(screen.getByText(/Paper or microfiche copies are available/i)).toBeInTheDocument();
    });

    // The key appears both as a citation chip and in the retrieved list,
    // so use getAllByText and assert it appears at least once.
    expect(screen.getAllByText('01:12.1:a::1').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/ANSWERED/i)).toBeInTheDocument();
    expect(screen.getByText(/4123 ms/i)).toBeInTheDocument();

    const call = fetchMock.mock.calls[0];
    expect(call[0]).toContain('/api/v1/answer');
    const body = JSON.parse((call[1] as RequestInit).body as string);
    expect(body).toMatchObject({
      as_of: '2018-06-01',
      mode: 'chronos',
      top_k: 5,
    });
  });

  it('renders an abstained response with the ABSTAINED badge', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          mode: 'chronos',
          as_of: '2018-06-01',
          question: 'q',
          answer: 'insufficient evidence',
          citations: [],
          abstained: true,
          parse_status: 'ok',
          parse_failures: 0,
          latency_ms: 3800,
          provider: 'ollama',
          model: 'llama3.2:3b',
          truncated: false,
          retrieved_clause_keys: ['01:12.1:a::1'],
          citation_verification: [],
        }),
      })
    );

    render(<AnswerCard />);
    fireEvent.click(screen.getByText(/Ask this corpus/i));
    fireEvent.click(screen.getByRole('button', { name: /^Ask$/i }));

    await waitFor(() => {
      expect(screen.getByText(/ABSTAINED/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/insufficient evidence/i)).toBeInTheDocument();
  });

  it('renders PARSE FAILED state when parse_status is failed', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          mode: 'chronos',
          as_of: '2018-06-01',
          question: 'q',
          answer: 'this is not json',
          citations: [],
          abstained: false,
          parse_status: 'failed',
          parse_failures: 2,
          latency_ms: 6000,
          provider: 'ollama',
          model: 'llama3.2:3b',
          truncated: false,
          retrieved_clause_keys: ['01:12.1:a::1'],
          citation_verification: [],
        }),
      })
    );

    render(<AnswerCard />);
    fireEvent.click(screen.getByText(/Ask this corpus/i));
    fireEvent.click(screen.getByRole('button', { name: /^Ask$/i }));

    await waitFor(() => {
      expect(screen.getByText(/PARSE FAILED/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/parse_failures:/i)).toBeInTheDocument();
    expect(screen.getByText('2')).toBeInTheDocument();
  });

  it('surfaces a network error as an inline message', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockRejectedValue(new TypeError('Failed to fetch'))
    );

    render(<AnswerCard />);
    fireEvent.click(screen.getByText(/Ask this corpus/i));
    fireEvent.click(screen.getByRole('button', { name: /^Ask$/i }));

    await waitFor(() => {
      expect(screen.getByText(/Failed to fetch|Backend unreachable/i)).toBeInTheDocument();
    });
  });
});