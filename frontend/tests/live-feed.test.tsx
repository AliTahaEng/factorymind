import { act, render, screen } from '@testing-library/react';
import { StrictMode } from 'react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { LiveFeedPanel } from '@/components/live-feed/LiveFeedPanel';
import { useAuthStore } from '@/store/auth';

class FakeSocket {
  static all: FakeSocket[] = [];
  onopen?: () => void;
  onclose?: () => void;
  onmessage?: (event: { data: string }) => void;
  isClosed = false;

  constructor(
    public url: string,
    public protocols?: string[]
  ) {
    FakeSocket.all.push(this);
  }
  close() {
    this.isClosed = true;
    setTimeout(() => this.onclose?.()); // a browser reports the close later
  }
}

const open = () => FakeSocket.all.filter((socket) => !socket.isClosed);

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('WebSocket', FakeSocket);
  FakeSocket.all = [];
  useAuthStore.setState({ token: 'a.jwt.token' });
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test('the token travels as a subprotocol, not in the address', () => {
  render(<LiveFeedPanel />);
  expect(open()[0].protocols).toEqual(['bearer', 'a.jwt.token']);
  expect(open()[0].url).not.toContain('a.jwt.token');
});

test('the badge follows the connection, not the arrival of messages', () => {
  render(<LiveFeedPanel />);
  expect(screen.getByText('Disconnected')).toBeTruthy();
  act(() => open()[0].onopen?.());
  expect(screen.getByText('Connected')).toBeTruthy();
  act(() => open()[0].onclose?.());
  expect(screen.getByText('Disconnected')).toBeTruthy();
});

test('leaving and coming back keeps one connection', () => {
  render(
    <StrictMode>
      <LiveFeedPanel />
    </StrictMode>
  );
  act(() => vi.advanceTimersByTime(60_000));
  expect(open()).toHaveLength(1);
});

test('a result is shown with its camera and its defect', () => {
  render(<LiveFeedPanel />);
  act(() =>
    open()[0].onmessage?.({
      data: JSON.stringify({
        image_id: 'img-1', inspection_id: 'abcdefgh-1234', camera_id: 'camera-01',
        defect_detected: true, defect_type: 'scratch', confidence: 0.91, anomaly_score: 0.7,
        timestamp: 1_790_000_000_000,
      }),
    })
  );
  expect(screen.getByText('camera-01')).toBeTruthy();
  expect(screen.getByText('scratch')).toBeTruthy();
});
