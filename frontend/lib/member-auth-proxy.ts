/** Bounded, single-attempt transport for cookie-bearing authentication calls. */
const REQUEST_LIMIT = 64 * 1024;
const RESPONSE_LIMIT = 1024 * 1024;

class BodyLimitError extends Error {}

async function readBounded(
  stream: ReadableStream<Uint8Array> | null,
  signal: AbortSignal,
  limit: number,
): Promise<Uint8Array<ArrayBuffer> | undefined> {
  if (!stream) return undefined;
  const reader = stream.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  const abort = () => { void reader.cancel().catch(() => {}); };
  signal.addEventListener("abort", abort, { once: true });
  try {
    signal.throwIfAborted();
    while (true) {
      const { value, done } = await reader.read();
      signal.throwIfAborted();
      if (done) break;
      size += value.byteLength;
      if (size > limit) throw new BodyLimitError();
      chunks.push(value);
    }
    const bytes = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length; }
    return bytes;
  } finally {
    signal.removeEventListener("abort", abort);
    void reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

export async function forwardMemberAuth(
  request: Request,
  pathParts: string[],
  apiBase: string,
  options: { fetchImpl?: typeof fetch; timeoutMs?: number } = {},
): Promise<Response> {
  const json = (detail: string, status: number) => Response.json(
    { detail }, { status, headers: { "cache-control": "no-store" } },
  );
  const incoming = new URL(request.url);
  const mutating = !["GET", "HEAD"].includes(request.method);
  // Do not discard the browser's CSRF evidence at this same-origin proxy.
  if (mutating && (
    request.headers.get("origin") !== incoming.origin ||
    request.headers.get("sec-fetch-site") === "cross-site"
  )) {
    void request.body?.cancel().catch(() => {});
    return json("Cross-site request blocked", 403);
  }
  if (!pathParts.length || pathParts.some(part => !/^[a-zA-Z0-9_-]+$/.test(part))) {
    void request.body?.cancel().catch(() => {});
    return json("Invalid authentication path", 400);
  }
  const controller = new AbortController();
  const disconnect = () => controller.abort();
  request.signal.addEventListener("abort", disconnect, { once: true });
  if (request.signal.aborted) disconnect();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? 15_000);
  let readingUpstream = false;
  try {
    const body = mutating
      ? await readBounded(request.body, controller.signal, REQUEST_LIMIT)
      : undefined;
    controller.signal.throwIfAborted();
    const target = new URL(`/api/auth/${pathParts.join("/")}`, apiBase);
    target.search = incoming.search;
    const headers = new Headers();
    for (const name of ["content-type", "cookie", "accept", "origin", "sec-fetch-site"]) {
      const value = request.headers.get(name);
      if (value) headers.set(name, value);
    }
    headers.set("x-forwarded-host", incoming.host);
    headers.set("x-forwarded-proto", incoming.protocol.slice(0, -1));
    const upstream = await (options.fetchImpl ?? fetch)(target, {
      method: request.method, headers, body, signal: controller.signal,
      cache: "no-store", redirect: "manual",
    });
    readingUpstream = true;
    const responseBody = await readBounded(upstream.body, controller.signal, RESPONSE_LIMIT);
    const responseHeaders = new Headers({ "cache-control": "no-store" });
    for (const name of ["content-type", "location", "retry-after"]) {
      const value = upstream.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    // Never comma-join cookies: Expires values themselves contain commas.
    for (const value of upstream.headers.getSetCookie()) {
      responseHeaders.append("set-cookie", value);
    }
    return new Response([204, 205, 304].includes(upstream.status) ? null : responseBody, {
      status: upstream.status, headers: responseHeaders,
    });
  } catch (error) {
    if (error instanceof BodyLimitError && !readingUpstream) {
      return json("Authentication request is too large", 413);
    }
    return json("Authentication service temporarily unavailable", 503);
  } finally {
    clearTimeout(timer);
    request.signal.removeEventListener("abort", disconnect);
    controller.abort();
  }
}
