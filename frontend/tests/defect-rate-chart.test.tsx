import { expect, test } from 'vitest';
import { hourLabel } from '@/components/analytics/DefectRateChart';

test('two hours of one day do not share a label', () => {
  const labels = ['2026-03-01T10:00:00Z', '2026-03-01T11:00:00Z'].map(hourLabel);
  expect(new Set(labels).size).toBe(2);
});
