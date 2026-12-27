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

function stubFrame(width: number, height: number) {
  vi.stubGlobal('createImageBitmap', async () => ({ width, height, close: vi.fn() }));
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(pen as never);
  stubFrame(800, 400);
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
  expect(pen.strokeRect).toHaveBeenLastCalledWith(128, 96, 64, 80);
  expect(screen.getByRole('img', { name: /1 bounding box: scratch/ })).toBeTruthy();
  expect(screen.getByText('x 20% y 30% w 10% h 25%')).toBeTruthy();
});

test.each([[96, 72], [640, 480], [4000, 3000]])('on a frame of %i x %i the label is as large as on any other', async (width, height) => {
  stubFrame(width, height);
  answerApi((config) => (config.url?.endsWith('/frame') ? new Blob(['jpeg']) : inspection));
  renderPage(<InspectionDetailPage />);

  await waitFor(() => expect(pen.drawImage).toHaveBeenCalled());
  const canvas = screen.getByRole<HTMLCanvasElement>('img');
  const [, , , labelHeight] = pen.fillRect.mock.lastCall!;
  expect(labelHeight / canvas.width).toBeCloseTo(26 / 640);
  expect(canvas.width / canvas.height).toBeCloseTo(4 / 3);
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
