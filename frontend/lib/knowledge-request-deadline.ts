/** A single request deadline includes headers, error bodies and successful JSON. */
export class KnowledgeRequestTimeout extends Error {
  constructor() {
    super("knowledge_request_timeout");
    this.name = "KnowledgeRequestTimeout";
  }
}

export async function withKnowledgeDeadline<T>(
  callerSignal: AbortSignal,
  operation: (signal: AbortSignal) => Promise<T>,
  timeoutMs = 45_000,
): Promise<T> {
  if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) throw new RangeError("Invalid knowledge request deadline");
  callerSignal.throwIfAborted();
  const transport = new AbortController();
  let timer: ReturnType<typeof setTimeout>;
  let cancel: () => void;
  const stopped = new Promise<never>((_resolve, reject) => {
    cancel = () => {
      const reason = callerSignal.reason ?? new DOMException("Request cancelled", "AbortError");
      transport.abort(reason);
      reject(reason);
    };
    callerSignal.addEventListener("abort", cancel, { once: true });
    timer = setTimeout(() => {
      const reason = new KnowledgeRequestTimeout();
      transport.abort(reason);
      reject(reason);
    }, timeoutMs);
  });
  try {
    // Race explicitly: a stalled body or mock that ignores abort cannot keep UI loading.
    return await Promise.race([
      Promise.resolve().then(() => {
        transport.signal.throwIfAborted();
        return operation(transport.signal);
      }),
      stopped,
    ]);
  } finally {
    clearTimeout(timer!);
    callerSignal.removeEventListener("abort", cancel!);
    transport.abort();
  }
}
