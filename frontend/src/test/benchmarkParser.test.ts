import { describe, it, expect } from 'vitest';
import fs from 'fs';
import path from 'path';
import { BenchmarkResponse } from '../api/types';
import { MOCK_BENCHMARK } from '../mock/fixtures';

describe('benchmark parser reads the real eval_results.json shape', () => {
  it('successfully parses and validates the real eval_results.json artifact', () => {
    const evalResultsPath = path.resolve(__dirname, '../../../eval/eval_results.json');
    expect(fs.existsSync(evalResultsPath)).toBe(true);

    const raw = fs.readFileSync(evalResultsPath, 'utf-8');
    const parsed = JSON.parse(raw) as BenchmarkResponse;

    // Verify root metadata
    expect(parsed.case_count).toBeGreaterThanOrEqual(20);
    expect(parsed.mode).toBe('keyword');
    expect(parsed.embedder).toBe('HashingEmbeddingProvider');
    expect(parsed.top_k).toBe(5);

    // Verify generic methods discovery
    expect(parsed.methods).toBeDefined();
    const methodKeys = Object.keys(parsed.methods!);
    expect(methodKeys).toContain('chronos');
    expect(methodKeys).toContain('standard');
    expect(methodKeys).toContain('post_filter');
    expect(methodKeys).toContain('soft_rerank');

    // Verify CHRONOS zero leakage vs Standard RAG leakage
    const chronosMethod = parsed.methods!['chronos'];
    const standardMethod = parsed.methods!['standard'];

    expect(chronosMethod.avg_leakage_rate).toBe(0.0);
    expect(chronosMethod.avg_hit_at_k).toBe(1.0);
    expect(standardMethod.avg_leakage_rate).toBeGreaterThan(0.4);

    // Verify per-case results structure
    expect(Array.isArray(parsed.cases)).toBe(true);
    const firstCase = parsed.cases[0];
    expect(firstCase.case_id).toBeDefined();
    expect(firstCase.as_of).toBeDefined();
    expect(firstCase.query).toBeDefined();
    expect(firstCase.results).toBeDefined();

    expect(firstCase.results!['chronos']).toBeDefined();
    expect(firstCase.results!['chronos'].leakage_rate).toBe(0.0);
    expect(firstCase.results!['standard']).toBeDefined();
    expect(firstCase.results!['standard'].hits).toBeGreaterThan(0);
  });

  it('validates mock fixture adheres to the same schema', () => {
    expect(MOCK_BENCHMARK.case_count).toBe(6);
    expect(MOCK_BENCHMARK.methods).toBeDefined();
    expect(MOCK_BENCHMARK.methods!['chronos'].avg_leakage_rate).toBe(0.0);
    expect(MOCK_BENCHMARK.cases[0].results).toBeDefined();
  });
});
