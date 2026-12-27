import { fireEvent, screen, waitFor } from '@testing-library/react';
import { AxiosError } from 'axios';
import { expect, test, vi } from 'vitest';
import InspectionsPage from '@/app/(app)/inspections/page';
import apiClient from '@/lib/api';
import { answerApi, renderPage } from './render';

const router = { push: vi.fn() };
vi.mock('next/navigation', () => ({ useRouter: () => router }));

const row = (id: string) => ({
  inspection_id: id, image_id: id, camera_id: 'camera-01', is_defective: false, defect_score: 0.1,
  inspected_at: '2026-03-01T10:00:00Z', bounding_boxes: [],
});

test('a search asks the API, from the first page on', async () => {
  const requests = answerApi(() => ({ items: [row('aaaaaaaa-1')], total: 45, page: 1, page_size: 20 }));
  renderPage(<InspectionsPage />);
  fireEvent.click(await screen.findByText('Next'));
  await waitFor(() => expect(requests.at(-1)?.params.page).toBe(2));

  fireEvent.change(screen.getByRole('searchbox'), { target: { value: ' camera-02 ' } });

  await waitFor(() => expect(requests.at(-1)?.params).toEqual({ page: 1, page_size: 20, search: 'camera-02' }));
});

test('each row can be opened from the keyboard', async () => {
  answerApi(() => ({ items: [row('aaaaaaaa-1')], total: 1, page: 1, page_size: 20 }));
  renderPage(<InspectionsPage />);
  const link = await screen.findByRole('link', { name: 'aaaaaaaa…' });
  expect(link.getAttribute('href')).toBe('/inspections/aaaaaaaa-1');
});

test('a failed request is not shown as an empty list', async () => {
  apiClient.defaults.adapter = async () => {
    throw new AxiosError('down');
  };
  renderPage(<InspectionsPage />);
  expect(await screen.findByText('Failed to load inspections.')).toBeTruthy();
});
