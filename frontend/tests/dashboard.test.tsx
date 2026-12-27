import { screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import DashboardPage from '@/app/(app)/dashboard/page';
import { answerApi, renderPage } from './render';

vi.mock('@/components/live-feed/LiveFeedPanel', () => ({ LiveFeedPanel: () => null }));
vi.mock('@/components/analytics/DefectRateChart', () => ({ DefectRateChart: () => null }));

test('the cards show what the API counted since local midnight', async () => {
  const midnight = new Date();
  midnight.setHours(0, 0, 0, 0);
  const requests = answerApi(() => ({
    since: midnight.toISOString(),
    inspections: 1234,
    defects: 321,
    active_cameras: 7,
    avg_processing_time_ms: 41.6,
  }));

  renderPage(<DashboardPage />);

  expect(await screen.findByText((1234).toLocaleString())).toBeTruthy();
  expect(screen.getByText('26.0%')).toBeTruthy();
  expect(screen.getByText('7')).toBeTruthy();
  expect(screen.getByText('42 ms')).toBeTruthy();
  expect(requests.map((r) => r.url)).toEqual(['/api/v1/analytics/summary']);
  expect(requests[0].params).toEqual({ since: midnight.toISOString() });
});

test('a day without inspections has no rate and no latency', async () => {
  answerApi(() => ({ inspections: 0, defects: 0, active_cameras: 0, avg_processing_time_ms: null }));
  renderPage(<DashboardPage />);
  expect(await screen.findAllByText('0')).toHaveLength(2);
  expect(screen.getAllByText('—')).toHaveLength(2);
});
