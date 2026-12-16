import { describe, it, expect } from 'vitest';
import { getTemporalTag, isClauseInForce, parseDate, formatDateISO } from './date';

describe('date utils & temporal validity smoke test', () => {
  it('correctly parses ISO strings to UTC date', () => {
    const d = parseDate('2018-06-01');
    expect(d).not.toBeNull();
    expect(formatDateISO(d)).toBe('2018-06-01');
  });

  it('determines VALID when as_of is inside [valid_from, valid_to)', () => {
    const tag = getTemporalTag('2018-01-01', '2020-01-01', '2018-06-01');
    expect(tag).toBe('VALID');
    expect(isClauseInForce('2018-01-01', '2020-01-01', '2018-06-01')).toBe(true);
  });

  it('determines VALID when valid_to is null and as_of >= valid_from', () => {
    const tag = getTemporalTag('2021-01-01', null, '2023-01-01');
    expect(tag).toBe('VALID');
    expect(isClauseInForce('2021-01-01', null, '2023-01-01')).toBe(true);
  });

  it('determines EXPIRED when as_of is on or after valid_to', () => {
    const tag = getTemporalTag('2018-01-01', '2020-01-01', '2020-01-01');
    expect(tag).toBe('EXPIRED');
    expect(isClauseInForce('2018-01-01', '2020-01-01', '2020-01-01')).toBe(false);

    const tagAfter = getTemporalTag('2018-01-01', '2020-01-01', '2022-01-01');
    expect(tagAfter).toBe('EXPIRED');
  });

  it('determines FUTURE when as_of is before valid_from', () => {
    const tag = getTemporalTag('2022-01-01', null, '2020-01-01');
    expect(tag).toBe('FUTURE');
    expect(isClauseInForce('2022-01-01', null, '2020-01-01')).toBe(false);
  });
});
