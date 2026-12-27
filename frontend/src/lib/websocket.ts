type MessageCallback = (data: unknown) => void;
type StatusCallback = (isConnected: boolean) => void;

const BASE_DELAY = 1000; // 1s
const MAX_DELAY = 30000; // 30s

export class WebSocketManager {
  private ws: WebSocket | null = null;
  private token: string | null = null;
  private messageCallbacks: MessageCallback[] = [];
  private statusCallbacks: StatusCallback[] = [];
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private attempt = 0;
  private shouldReconnect = false;

  connect(token: string): void {
    this.token = token;
    this.shouldReconnect = true;
    this.attempt = 0;
    this._open();
  }

  disconnect(): void {
    this.shouldReconnect = false;
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.ws) {
      // Its late onclose would otherwise reconnect beside the next connection
      this.ws.onclose = null;
      this.ws.close();
      this.ws = null;
    }
  }

  onMessage(cb: MessageCallback): () => void {
    this.messageCallbacks.push(cb);
    return () => {
      this.messageCallbacks = this.messageCallbacks.filter((fn) => fn !== cb);
    };
  }

  onStatus(cb: StatusCallback): () => void {
    this.statusCallbacks.push(cb);
    return () => {
      this.statusCallbacks = this.statusCallbacks.filter((fn) => fn !== cb);
    };
  }

  private _open(): void {
    if (!this.token) return;
    const wsBase = process.env.NEXT_PUBLIC_WS_URL ?? 'ws://localhost:8000';
    // A browser cannot set headers on a WebSocket, and a token in the URL ends up in logs
    const ws = new WebSocket(`${wsBase}/ws/live-feed`, ['bearer', this.token]);
    this.ws = ws;

    ws.onopen = () => {
      this.attempt = 0;
      this.statusCallbacks.forEach((cb) => cb(true));
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data as string);
        this.messageCallbacks.forEach((cb) => cb(data));
      } catch {
        // ignore malformed JSON
      }
    };

    ws.onclose = () => {
      this.ws = null;
      this.statusCallbacks.forEach((cb) => cb(false));
      if (this.shouldReconnect) {
        const delay = Math.min(BASE_DELAY * 2 ** this.attempt, MAX_DELAY);
        this.attempt += 1;
        this.reconnectTimer = setTimeout(() => this._open(), delay);
      }
    };
  }
}

export const wsManager = new WebSocketManager();
