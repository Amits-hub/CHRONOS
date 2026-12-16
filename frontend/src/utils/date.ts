import { TemporalTag } from '../api/types';

/**
 * Single centralized date parser for ISO strings from the API or date inputs.
 * Normalizes input to a Date object at UTC midnight for YYYY-MM-DD strings.
 */
export function parseDate(input: string | Date | null | undefined): Date | null {
  if (!input) return null;
  if (input instanceof Date) return isNaN(input.getTime()) ? null : input;

  // Handle YYYY-MM-DD format as UTC midnight
  if (/^\d{4}-\d{2}-\d{2}$/.test(input)) {
    const [year, month, day] = input.split('-').map(Number);
    return new Date(Date.UTC(year, month - 1, day, 0, 0, 0, 0));
  }

  const parsed = new Date(input);
  return isNaN(parsed.getTime()) ? null : parsed;
}

/**
 * Formats a date into YYYY-MM-DD string.
 */
export function formatDateISO(date: Date | string | null | undefined): string {
  const d = parseDate(date);
  if (!d) return '';
  return d.toISOString().slice(0, 10);
}

/**
 * Formats a date for human display (e.g., "June 1, 2018").
 */
export function formatDateHuman(date: Date | string | null | undefined): string {
  const d = parseDate(date);
  if (!d) return '—';
  return d.toLocaleDateString('en-US', {
    timeZone: 'UTC',
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

/**
 * Determines whether a clause is VALID, EXPIRED, or FUTURE relative to an as_of date.
 * Rule: valid_from <= as_of < valid_to (half-open interval, null valid_to means open-ended)
 */
export function getTemporalTag(
  validFrom: string | Date,
  validTo: string | Date | null | undefined,
  asOf: string | Date
): TemporalTag {
  const vFrom = parseDate(validFrom);
  const target = parseDate(asOf);

  if (!vFrom || !target) return 'VALID';

  // If the clause starts after the query date, it's from the future
  if (vFrom.getTime() > target.getTime()) {
    return 'FUTURE';
  }

  // If the clause closed on or before the query date, it has expired
  if (validTo) {
    const vTo = parseDate(validTo);
    if (vTo && vTo.getTime() <= target.getTime()) {
      return 'EXPIRED';
    }
  }

  return 'VALID';
}

/**
 * Check if a clause is currently in force on asOf date
 */
export function isClauseInForce(
  validFrom: string | Date,
  validTo: string | Date | null | undefined,
  asOf: string | Date
): boolean {
  return getTemporalTag(validFrom, validTo, asOf) === 'VALID';
}
