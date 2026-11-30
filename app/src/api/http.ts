/** Minimal typed JSON-over-HTTP transport with timeouts and structured errors. */

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly path: string,
    message: string,
    readonly body?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }

  /** True when the backend could not be reached at all (as opposed to an HTTP error). */
  get unreachable(): boolean {
    return this.status === 0;
  }
}

export interface HttpOptions {
  timeoutMs?: number;
  signal?: AbortSignal;
}

export class HttpTransport {
  constructor(
    readonly baseUrl: string,
    private readonly defaultTimeoutMs = 15000,
  ) {}

  get<T>(path: string, query?: Record<string, string | number | undefined>, opts?: HttpOptions) {
    return this.request<T>("GET", path + HttpTransport.qs(query), undefined, opts);
  }

  post<T>(path: string, body?: unknown, opts?: HttpOptions) {
    return this.request<T>("POST", path, body ?? {}, opts);
  }

  /** ws:// URL for a path on the same host. */
  wsUrl(path: string): string {
    return this.baseUrl.replace(/^http/, "ws") + path;
  }

  private static qs(query?: Record<string, string | number | undefined>): string {
    if (!query) return "";
    const parts = Object.entries(query)
      .filter(([, v]) => v !== undefined)
      .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`);
    return parts.length ? `?${parts.join("&")}` : "";
  }

  private async request<T>(
    method: string,
    path: string,
    body: unknown,
    opts: HttpOptions = {},
  ): Promise<T> {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), opts.timeoutMs ?? this.defaultTimeoutMs);
    opts.signal?.addEventListener("abort", () => ctrl.abort());
    let res: Response;
    try {
      res = await fetch(this.baseUrl + path, {
        method,
        headers: body === undefined ? {} : { "content-type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: ctrl.signal,
      });
    } catch (err) {
      throw new ApiError(0, path, `backend unreachable (${(err as Error).message})`);
    } finally {
      clearTimeout(timer);
    }
    const text = await res.text();
    let parsed: unknown = undefined;
    if (text) {
      try {
        parsed = JSON.parse(text);
      } catch {
        parsed = text;
      }
    }
    if (!res.ok) {
      throw new ApiError(res.status, path, HttpTransport.errorMessage(res.status, parsed), parsed);
    }
    return parsed as T;
  }

  /** FastAPI returns {detail: ...}; our backend returns {error_code, message}. Accept both. */
  private static errorMessage(status: number, body: unknown): string {
    if (body && typeof body === "object") {
      const b = body as Record<string, unknown>;
      const msg = b.message ?? b.detail ?? b.error;
      if (typeof msg === "string") return msg;
      if (msg !== undefined) return JSON.stringify(msg);
    }
    return typeof body === "string" && body ? body : `HTTP ${status}`;
  }
}
