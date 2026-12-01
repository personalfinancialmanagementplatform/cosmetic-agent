/** Exact browser-origin policy for the hosted photo gateway. No wildcard CORS. */
const DEFAULT_ORIGINS = "https://www.blinkai.tw,https://blinkai.tw";

function configuredOrigins(): Set<string> {
  const result = new Set<string>();
  for (const entry of (process.env.PHOTO_ALLOWED_ORIGINS ?? DEFAULT_ORIGINS).split(",")) {
    const value = entry.trim();
    try {
      const url = new URL(value);
      if (url.protocol === "https:" && url.origin === value && !url.username && !url.password) result.add(value);
    } catch { /* Invalid configuration never grants access. */ }
  }
  return result;
}

export function photoOriginAllowed(request: Request): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return false;
  try {
    const source = new URL(origin);
    const target = new URL(request.url);
    if (source.origin !== origin || !["https:", "http:"].includes(source.protocol) || source.username || source.password) return false;
    const sameOrigin = source.protocol === target.protocol && source.host === (request.headers.get("host") || target.host).toLowerCase();
    return sameOrigin || configuredOrigins().has(origin);
  } catch { return false; }
}

export function photoCors(response: Response, request?: Request): Response {
  response.headers.set("Vary", "Origin");
  response.headers.set("Cache-Control", "no-store");
  if (request && photoOriginAllowed(request)) {
    response.headers.set("Access-Control-Allow-Origin", request.headers.get("origin")!);
    response.headers.set("Access-Control-Allow-Credentials", "true");
  }
  return response;
}

export function photoPreflight(request: Request): Response {
  const method = request.headers.get("access-control-request-method") || "";
  const headers = (request.headers.get("access-control-request-headers") || "")
    .split(",").map(value => value.trim().toLowerCase()).filter(Boolean);
  if (!photoOriginAllowed(request)) return photoCors(Response.json({ error: "origin_not_allowed" }, { status: 403 }), request);
  if (!["GET", "POST"].includes(method) || headers.some(value => value !== "content-type")) {
    return photoCors(Response.json({ error: "preflight_not_allowed" }, { status: 403 }), request);
  }
  const response = photoCors(new Response(null, { status: 204 }), request);
  response.headers.set("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  response.headers.set("Access-Control-Allow-Headers", "Content-Type");
  response.headers.set("Vary", "Origin, Access-Control-Request-Method, Access-Control-Request-Headers");
  return response;
}
