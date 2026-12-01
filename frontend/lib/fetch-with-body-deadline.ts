/** One bounded attempt for non-streaming API responses, including their bodies. */
export class RequestDeadlineExceeded extends Error {
  constructor() {
    super("請求等候逾時，請先確認操作結果，系統不會自動重送。");
    this.name = "RequestDeadlineExceeded";
  }
}

type Options = {
  timeoutMs: number;
  maxBytes?: number;
  fetchImpl?: typeof fetch;
};

/** Do not use for SSE, downloads or model token streams. */
export async function fetchWithBodyDeadline(
  input: RequestInfo | URL,
  init: RequestInit,
  { timeoutMs, maxBytes = 2 * 1024 * 1024, fetchImpl = fetch }: Options,
): Promise<Response> {
  const controller = new AbortController();
  const callerSignals = [init.signal, input instanceof Request ? input.signal : null]
    .filter((signal): signal is AbortSignal => Boolean(signal));
  let rejectAbort: (reason: unknown) => void = () => {};
  let cancelBody: (() => void) | undefined;
  const aborted = new Promise<never>((_, reject) => { rejectAbort = reject; });
  const abort = (reason: unknown) => {
    if (controller.signal.aborted) return;
    controller.abort(reason);
    cancelBody?.();
    rejectAbort(reason);
  };
  const listeners = callerSignals.map(signal => {
    const listener = () => abort(signal.reason ?? new DOMException("Aborted", "AbortError"));
    signal.addEventListener("abort", listener, { once: true });
    if (signal.aborted) listener();
    return { signal, listener };
  });
  const timer = setTimeout(() => abort(new RequestDeadlineExceeded()), timeoutMs);

  const work = async () => {
    controller.signal.throwIfAborted();
    const response = await fetchImpl(input, { ...init, signal: controller.signal });
    if (controller.signal.aborted) {
      void response.body?.cancel().catch(() => {});
      controller.signal.throwIfAborted();
    }
    if (!response.body) return response;
    const reader = response.body.getReader();
    cancelBody = () => { void reader.cancel().catch(() => {}); };
    const chunks: Uint8Array[] = [];
    let length = 0;
    try {
      while (true) {
        const { done, value } = await reader.read();
        controller.signal.throwIfAborted();
        if (done) break;
        length += value.byteLength;
        if (length > maxBytes) throw new Error("伺服器回應過大，請稍後再試。");
        chunks.push(value);
      }
      const bytes = new Uint8Array(length);
      let offset = 0;
      for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
      return new Response(bytes, {
        status: response.status, statusText: response.statusText, headers: response.headers,
      });
    } finally {
      cancelBody();
      reader.releaseLock();
    }
  };

  try {
    // A caller can stop waiting even if a mock/transport ignores AbortSignal.
    return await Promise.race([work(), aborted]);
  } finally {
    clearTimeout(timer);
    for (const { signal, listener } of listeners) signal.removeEventListener("abort", listener);
  }
}
