import { describe, it, expect, vi, beforeEach } from 'vitest';
import { api, ApiError, buildCurlCommand } from '../api/client';

describe('API client error normalisation and abort handling', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('builds curl commands with headers and body', () => {
    const curl = buildCurlCommand('/api/v1/search', {
      method: 'POST',
      body: { query: 'test', as_of: '2022-01-01' },
    });
    expect(curl).toContain("curl -X POST");
    expect(curl).toContain("http://127.0.0.1:8000/api/v1/search");
    expect(curl).toContain("-H 'Content-Type: application/json'");
    expect(curl).toContain('"query":"test"');
  });

  it('normalises HTTP error responses into ApiError with detail', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 404,
        statusText: 'Not Found',
        json: async () => ({ detail: 'Clause key not found' }),
      })
    );

    await expect(api.getTimeline('invalid_key')).rejects.toThrow(ApiError);
    try {
      await api.getTimeline('invalid_key');
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError);
      const apiErr = err as ApiError;
      expect(apiErr.status).toBe(404);
      expect(apiErr.detail).toBe('Clause key not found');
    }
  });

  it('normalises network failures to status 0 and Backend unreachable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockRejectedValue(new TypeError('Failed to fetch'))
    );

    try {
      await api.getHealth();
      expect.fail('Should have thrown');
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError);
      const apiErr = err as ApiError;
      expect(apiErr.status).toBe(0);
      expect(apiErr.message).toBe('Backend unreachable');
      expect(apiErr.detail).toBe('Failed to fetch');
    }
  });

  it('preserves AbortError without wrapping when request is cancelled', async () => {
    const abortErr = new DOMException('The user aborted a request.', 'AbortError');
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(abortErr));

    try {
      await api.getHealth();
      expect.fail('Should have thrown abort error');
    } catch (err) {
      expect(err).not.toBeInstanceOf(ApiError);
      expect((err as Error).name).toBe('AbortError');
    }
  });
});
