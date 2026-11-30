/** A typed JSON WebSocket with optional automatic reconnect. */

export type SocketStatus = "connecting" | "open" | "closed";

export interface SocketOptions {
  /** Reconnect after an unexpected close. Off for one-shot streams such as a backtest run. */
  reconnect?: boolean;
  maxBackoffMs?: number;
}

type Handler<T> = (msg: T) => void;

export class JsonSocket<TIn, TOut = never> {
  private ws: WebSocket | null = null;
  private readonly handlers = new Set<Handler<TIn>>();
  private readonly statusHandlers = new Set<Handler<SocketStatus>>();
  private backoff = 500;
  private closedByUser = false;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  status: SocketStatus = "closed";

  constructor(
    readonly url: string,
    private readonly opts: SocketOptions = {},
  ) {}

  open(): this {
    this.closedByUser = false;
    this.connect();
    return this;
  }

  onMessage(fn: Handler<TIn>): () => void {
    this.handlers.add(fn);
    return () => this.handlers.delete(fn);
  }

  onStatus(fn: Handler<SocketStatus>): () => void {
    this.statusHandlers.add(fn);
    return () => this.statusHandlers.delete(fn);
  }

  send(msg: TOut): boolean {
    if (this.ws?.readyState !== WebSocket.OPEN) return false;
    this.ws.send(JSON.stringify(msg));
    return true;
  }

  close(): void {
    this.closedByUser = true;
    if (this.retryTimer) clearTimeout(this.retryTimer);
    this.ws?.close();
    this.ws = null;
    this.setStatus("closed");
  }

  private connect(): void {
    this.setStatus("connecting");
    const ws = new WebSocket(this.url);
    this.ws = ws;
    ws.onopen = () => {
      this.backoff = 500;
      this.setStatus("open");
    };
    ws.onmessage = (ev) => {
      let msg: TIn;
      try {
        msg = JSON.parse(String(ev.data)) as TIn;
      } catch {
        console.warn("socket: dropped non-JSON frame", this.url);
        return;
      }
      for (const fn of this.handlers) fn(msg);
    };
    ws.onclose = () => {
      if (this.ws !== ws) return;
      this.ws = null;
      this.setStatus("closed");
      if (this.opts.reconnect && !this.closedByUser) {
        this.retryTimer = setTimeout(() => this.connect(), this.backoff);
        this.backoff = Math.min(this.backoff * 2, this.opts.maxBackoffMs ?? 8000);
      }
    };
    ws.onerror = () => {
      /* onclose follows and handles retry */
    };
  }

  private setStatus(s: SocketStatus): void {
    if (this.status === s) return;
    this.status = s;
    for (const fn of this.statusHandlers) fn(s);
  }
}
