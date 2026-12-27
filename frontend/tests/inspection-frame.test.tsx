import { screen, waitFor } from '@testing-library/react';
import { AxiosError } from 'axios';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import InspectionDetailPage from '@/app/(app)/inspections/[id]/page';
import apiClient from '@/lib/api';
import { answerApi, renderPage } from './render';

vi.mock('next/navigation', () => ({
  useParams: () => ({ id: 'ins-1' }),
  useRouter: () => ({ back: vi.fn() }),
}));

const inspection = {
  inspection_id: 'ins-1', image_id: 'img-1', camera_id: 'camera-01', product_id: null,
  is_defective: true, defect_score: 0.9, anomaly_score: 0.7, classification_label: 'scratch',
  bounding_boxes: [{ x: 0.2, y: 0.3, w: 0.1, h: 0.25, label: 'scratch', confidence: 0.9 }],
  processing_time_ms: 12, model_version: 'stub-adapter', inspected_at: '2026-03-01T10:00:00Z',
};

const pen = {
  scale: vi.fn(), drawImage: vi.fn(), strokeRect: vi.fn(), fillRect: vi.fn(), fillText: vi.fn(),
  measureText: () => ({ width: 40 }),
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(pen as never);
  vi.stubGlobal('createImageBitmap', async () => ({ width: 800, height: 400, close: vi.fn() }));
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

test('the boxes are drawn over the stored frame, in its own proportions', async () => {
  const requests = answerApi((config) => (config.url?.endsWith('/frame') ? new Blob(['jpeg']) : inspection));
  renderPage(<InspectionDetailPage />);

  await waitFor(() => expect(pen.drawImage).toHaveBeenCalled());
  expect(requests.at(-1)?.url).toBe('/api/v1/inspections/ins-1/frame');
  expect(pen.strokeRect).toHaveBeenLastCalledWith(160, 120, 80, 100);
  expect(screen.getByRole('img', { name: /1 bounding box: scratch/ })).toBeTruthy();
  expect(screen.getByText('x 20% y 30% w 10% h 25%')).toBeTruthy();
});

test('without a stored frame the boxes stand on an empty one, and the page says so', async () => {
  answerApi((config) => {
    if (!config.url?.endsWith('/frame')) return inspection;
    throw new AxiosError('missing', undefined, config, null, {
      status: 404, data: {}, statusText: '', headers: {}, config,
    });
  });
  renderPage(<InspectionDetailPage />);

  expect(await screen.findByText(/frame of this inspection is not stored/)).toBeTruthy();
  expect(pen.drawImage).not.toHaveBeenCalled();
  expect(pen.strokeRect).toHaveBeenLastCalledWith(128, 192, 64, 160);
});

test('the page names the stub as a stub', async () => {
  answerApi((config) => (config.url?.endsWith('/frame') ? new Blob() : inspection));
  renderPage(<InspectionDetailPage />);
  expect(await screen.findByText(/random scores and one fixed box/)).toBeTruthy();
});
