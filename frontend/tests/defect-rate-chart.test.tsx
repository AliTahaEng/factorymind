import { act, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { DefectRateChart, hourLabel } from '@/components/analytics/DefectRateChart';
import { answerApi, renderPage } from './render';

afterEach(() => {
  vi.useRealTimers();
});

test('two hours of one day do not share a label', () => {
  const labels = ['2026-03-01T10:00:00Z', '2026-03-01T11:00:00Z'].map(hourLabel);
  expect(new Set(labels).size).toBe(2);
});

test('an open page asks again every minute, and keeps what it has when one answer fails', async () => {
  vi.useFakeTimers();
  const requests = answerApi(() => {
    if (requests.length === 2) throw new Error('the API is restarting');
    return { data: [], days: 7 };
  });
  renderPage(<DefectRateChart />);

  await act(() => vi.advanceTimersByTimeAsync(1_000));
  expect(requests).toHaveLength(1);
  await act(() => vi.advanceTimersByTimeAsync(60_000));
  expect(requests).toHaveLength(2);
  expect(screen.getByText(/No defect data yet/)).toBeTruthy();
  await act(() => vi.advanceTimersByTimeAsync(60_000));
  expect(requests).toHaveLength(3);
});
