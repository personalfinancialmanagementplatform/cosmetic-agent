import { NextRequest, NextResponse } from "next/server";
import { serverMemberAuthOrigin } from "@/lib/api-origin";
import { PhotoRequestError, PhotoRequestGate, photoModelOrigin, readPhotoJson } from "@/lib/photo-request-limits";
import { photoCors, photoOriginAllowed, photoPreflight } from "@/lib/photo-origin-policy";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const configuredService = process.env.PHOTO_MODEL_BASE_URL || "http://127.0.0.1:8025";
const service = photoModelOrigin(configuredService);
const gate = new PhotoRequestGate();
const healthGate = new PhotoRequestGate(2);
const json = (body: unknown, status = 200) => NextResponse.json(body, {
  status, headers: { "Cache-Control": "no-store" },
});

const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);
const text = (value: unknown, max: number, empty = false): value is string =>
  typeof value === "string" && (empty || value.trim().length > 0) && Array.from(value).length <= max;

async function upstreamJson(response: Response, signal: AbortSignal, maxBytes: number, timeoutMs: number) {
  try {
    if (!/^application\/(?:[a-z0-9.+-]*\+)?json(?:\s*;|$)/i.test(response.headers.get("content-type") || "") || !response.body) {
      throw new Error("invalid_upstream");
    }
    const payload = await readPhotoJson(response.body, { signal, maxBytes, timeoutMs });
    if (!object(payload)) throw new Error("invalid_upstream");
    return payload;
  } catch {
    // Malformed/oversized upstream bodies are server failures, not upload errors.
    throw new Error("invalid_upstream");
  } finally { void response.body?.cancel().catch(() => {}); }
}

const twinRegionIds = ["forehead", "periorbital_left", "periorbital_right", "perinasal", "left_cheek", "right_cheek", "chin"];
const inRange = (value: unknown, min: number, max: number): value is number =>
  typeof value === "number" && Number.isFinite(value) && value >= min && value <= max;
const twinDimension = (value: unknown) => Number.isSafeInteger(value) && (value as number) > 0 && (value as number) <= 20_000;

/** MedSigLIP region result is optional: anything off-contract drops only `twin`, never the Qwen report. */
function publicTwin(value: unknown): Record<string, unknown> | undefined {
  if (!object(value) || typeof value.status !== "string" || !["ok", "no_face", "low_quality", "unavailable"].includes(value.status) ||
      typeof value.source !== "string" || !["experimental_msl", "demo"].includes(value.source)) return undefined;
  const twin: Record<string, unknown> = { status: value.status, source: value.source, face: null, regions: [], landmarks: null, image: null };
  if (value.inference_seconds !== undefined) {
    if (!inRange(value.inference_seconds, 0, 3600)) return undefined;
    twin.inference_seconds = value.inference_seconds;
  }
  if (value.status !== "ok") return twin;
  const face = value.face;
  if (!object(face) || !(face.severity === null || inRange(face.severity, 30, 100)) || typeof face.refer !== "boolean" ||
      face.refer !== (face.severity !== null && (face.severity as number) >= 61)) return undefined;
  const regions = value.regions;
  if (!Array.isArray(regions) || regions.length !== twinRegionIds.length) return undefined;
  const seen = new Set<string>();
  const safeRegions = [];
  for (const region of regions) {
    if (!object(region) || typeof region.id !== "string" || !twinRegionIds.includes(region.id) || seen.has(region.id) ||
        typeof region.visible !== "boolean" ||
        !(region.severity === null || inRange(region.severity, 10, 70)) ||
        !(region.count === null || inRange(region.count, 0, 10_000)) ||
        (!region.visible && (region.severity !== null || region.count !== null))) return undefined;
    seen.add(region.id);
    safeRegions.push({ id: region.id, severity: region.severity, count: region.count, visible: region.visible });
  }
  const landmarks = value.landmarks;
  if (landmarks !== null && landmarks !== undefined) {
    if (!Array.isArray(landmarks) || (landmarks.length !== 468 && landmarks.length !== 478) ||
        !landmarks.every(point => Array.isArray(point) && point.length === 2 && inRange(point[0], 0, 1) && inRange(point[1], 0, 1))) return undefined;
    twin.landmarks = landmarks.map(point => [point[0], point[1]]);
  }
  const image = value.image;
  if (image !== null && image !== undefined) {
    if (!object(image) || !twinDimension(image.width) || !twinDimension(image.height)) return undefined;
    twin.image = { width: image.width, height: image.height };
  }
  twin.face = { severity: face.severity, refer: face.refer };
  twin.regions = safeRegions;
  return twin;
}

/** `PHOTO_TWIN_USER_IDS`: unset or empty → nobody gets `twin`; `*` → every signed-in account; otherwise a comma-separated allowlist. */
function twinAllowed(userId: string) {
  const allowed = (process.env.PHOTO_TWIN_USER_IDS || "").split(",").map(value => value.trim()).filter(Boolean);
  return allowed.includes("*") || allowed.includes(userId);
}

function publicReport(payload: Record<string, unknown>, sample: boolean, includeTwin: boolean) {
  const status = payload.status;
  if (typeof status !== "string" || !["needs_confirmation", "needs_retake", "invalid_model_output"].includes(status)) throw new Error("invalid_upstream");
  const result: Record<string, unknown> = {
    status, source: "experimental_vlm", input_source: sample ? "public_sample" : "user_photo",
    requires_user_confirmation: true, eligible_for_auto_save: false, severity: null,
  };
  if (typeof payload.inference_seconds === "number" && Number.isFinite(payload.inference_seconds) && payload.inference_seconds >= 0) {
    result.inference_seconds = payload.inference_seconds;
  }
  const twin = includeTwin ? publicTwin(payload.twin) : undefined;
  if (twin) result.twin = twin;
  // Invalid model text/error details are internal; retain the explicit product state.
  if (status === "invalid_model_output") return result;
  const observation = payload.observation;
  if (!object(observation) || typeof observation.image_scope !== "string" || !["face", "skin_closeup", "non_skin", "uncertain"].includes(observation.image_scope) ||
      !Array.isArray(observation.observations) || observation.observations.length > 12 ||
      !Array.isArray(observation.limitations) || observation.limitations.length > 8 ||
      !observation.limitations.every(value => text(value, 240)) || !text(observation.follow_up_question, 240, true)) throw new Error("invalid_upstream");
  const skin = observation.image_scope === "face" || observation.image_scope === "skin_closeup";
  if ((skin && (status !== "needs_confirmation" || observation.limitations.length === 0)) ||
      (!skin && (status !== "needs_retake" || observation.observations.length !== 0))) throw new Error("invalid_upstream");
  const findings = observation.observations.map(value => {
    if (!object(value) || typeof value.tag !== "string" || !["acne_like_bumps", "redness", "dark_marks", "flaking"].includes(value.tag) ||
        typeof value.region !== "string" || !["forehead", "cheek", "nose", "chin", "eye_area", "unknown"].includes(value.region) || !text(value.evidence, 240)) throw new Error("invalid_upstream");
    return { tag: value.tag, region: value.region, evidence: value.evidence };
  });
  result.observation = { image_scope: observation.image_scope, observations: findings,
    limitations: observation.limitations, follow_up_question: observation.follow_up_question };
  const quality = payload.quality;
  if (object(quality)) {
    const safeQuality: Record<string, unknown> = {};
    for (const key of ["width", "height"]) if (Number.isSafeInteger(quality[key]) && (quality[key] as number) > 0 && (quality[key] as number) <= 25_000_000) safeQuality[key] = quality[key];
    if (typeof quality.brightness === "number" && Number.isFinite(quality.brightness) && quality.brightness >= 0 && quality.brightness <= 255) safeQuality.brightness = quality.brightness;
    if (Array.isArray(quality.reasons)) safeQuality.reasons = quality.reasons.filter(value => typeof value === "string" && ["too_small", "too_dark", "too_bright", "low_contrast"].includes(value));
    result.quality = safeQuality;
  }
  return result;
}

const upstreamErrors: Record<number, readonly string[]> = {
  400: ["invalid_image", "missing_image"], 413: ["image_too_large"], 429: ["busy"],
  503: ["model_starting", "inference_unavailable", "sample_unavailable"],
};

async function readHealth(request?: NextRequest) {
  if (!service) return json({ ready: false, error: "inference_unavailable" }, 503);
  const release = healthGate.enter();
  if (!release) return json({ ready: false, error: "inference_unavailable" }, 503);
  try {
    const signal = AbortSignal.any([AbortSignal.timeout(3000), ...(request ? [request.signal] : [])]);
    const response = await fetch(service + "/health", { cache: "no-store", redirect: "error", signal });
    const payload = await upstreamJson(response, signal, 4096, 3000);
    if (!response.ok || typeof payload.ready !== "boolean" || (payload.failed !== undefined && typeof payload.failed !== "boolean") ||
        (payload.busy !== undefined && typeof payload.busy !== "boolean")) throw new Error("invalid_upstream");
    const ready = payload.ready && payload.failed !== true;
    return json({ ready, ...(typeof payload.busy === "boolean" ? { busy: payload.busy } : {}),
      ...(!ready ? { error: payload.failed === true ? "inference_unavailable" : "model_starting" } : {}) }, ready ? 200 : 503);
  } catch { return json({ ready: false, error: "inference_unavailable" }, 503); }
  finally { release(); }
}

async function analyzePhoto(request: NextRequest) {
  // Hosted API cookies stay on the API domain and never reach the model service.
  if (!photoOriginAllowed(request)) {
    void request.body?.cancel().catch(() => {});
    return json({ error: "origin_not_allowed" }, 403);
  }
  if (request.signal.aborted) {
    void request.body?.cancel().catch(() => {});
    return json({ error: "request_aborted" }, 400);
  }
  const release = gate.enter();
  if (!release) {
    void request.body?.cancel().catch(() => {});
    return json({ error: "busy" }, 429);
  }
  try {
    let userId = "";
    try {
      const headers = new Headers({ Accept: "application/json" });
      headers.set("cookie", request.headers.get("cookie") || "");
      headers.set("x-forwarded-host", request.headers.get("host") || "");
      headers.set("x-forwarded-proto", request.nextUrl.protocol.replace(":", ""));
      const signal = AbortSignal.any([AbortSignal.timeout(10000), request.signal]);
      const auth = await fetch(serverMemberAuthOrigin() + "/api/auth/session", {
        headers, cache: "no-store", redirect: "error", signal,
      });
      if (auth.status === 401) { void auth.body?.cancel().catch(() => {}); return json({ error: "login_required" }, 401); }
      if (auth.status === 403) { void auth.body?.cancel().catch(() => {}); return json({ error: "access_denied" }, 403); }
      if (!auth.ok) { void auth.body?.cancel().catch(() => {}); return json({ error: "auth_unavailable" }, 503); }
      const payload = await upstreamJson(auth, signal, 16384, 10000);
      const account = payload.account || payload;
      if (!object(account) || typeof account.user_id !== "string" || !account.user_id.trim() || account.user_id.length > 128) return json({ error: "login_required" }, 401);
      userId = account.user_id;
    } catch {
      if (request.signal.aborted) throw new PhotoRequestError(400, "request_aborted");
      return json({ error: "auth_unavailable" }, 503);
    }

    if (!service) return json({ error: "inference_unavailable" }, 503);
    gate.takeUserQuota(userId);
    const max = 5 * 1024 * 1024;
    const length = request.headers.get("content-length");
    if (length !== null && (!/^\d+$/.test(length) || !Number.isSafeInteger(Number(length)))) return json({ error: "invalid_request" }, 400);
    if (Number(length || 0) > max) return json({ error: "image_too_large" }, 413);
    if (!request.body) return json({ error: "missing_image" }, 400);
    const decoded = await readPhotoJson(request.body, { maxBytes: max, signal: request.signal });
    if (!decoded || typeof decoded !== "object" || Array.isArray(decoded)) return json({ error: "missing_image" }, 400);
    const body = decoded as Record<string, unknown>;
    if (body.sample !== true && typeof body.image_base64 !== "string") {
      return json({ error: "missing_image" }, 400);
    }
    const sample = body.sample === true;
    if (!sample) {
      const encoded = body.image_base64 as string;
      if (!encoded.length) return json({ error: "missing_image" }, 400);
      if (encoded.length > 4 * 1024 * 1024) return json({ error: "image_too_large" }, 413);
      if (encoded.length % 4 !== 0 || !/^[A-Za-z0-9+/]+={0,2}$/.test(encoded)) return json({ error: "invalid_image" }, 400);
      const bytes = Buffer.from(encoded, "base64");
      if (!bytes.length || bytes.toString("base64") !== encoded) return json({ error: "invalid_image" }, 400);
    }
    const includeTwin = twinAllowed(userId);
    // No body/image logging or storage; the GPU service decodes uploaded bytes in memory.
    const signal = AbortSignal.any([AbortSignal.timeout(90000), request.signal]);
    const response = await fetch(service + "/analyze", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sample, ...(!sample ? { image_base64: body.image_base64 } : {}), note: typeof body.note === "string" ? body.note.slice(0, 500) : "", ...(includeTwin ? { twin: true } : {}) }),
      cache: "no-store", redirect: "error", signal,
    });
    const payload = await upstreamJson(response, signal, 65536, 90000);
    if (!response.ok) {
      if (typeof payload.error === "string" && upstreamErrors[response.status]?.includes(payload.error)) return json({ error: payload.error }, response.status);
      return json({ error: "inference_unavailable" }, 503);
    }
    if (response.status !== 200) return json({ error: "inference_unavailable" }, 503);
    return json(publicReport(payload, sample, includeTwin));
  } catch (error) {
    if (request.signal.aborted) return json({ error: "request_aborted" }, 400);
    if (error instanceof PhotoRequestError) return json({ error: error.code }, error.status);
    return json({ error: "inference_unavailable" }, 503);
  } finally {
    void request.body?.cancel().catch(() => {});
    release();
  }
}

export async function GET(request?: NextRequest) {
  if (request?.headers.get("origin") && !photoOriginAllowed(request)) {
    return photoCors(json({ ready: false, error: "origin_not_allowed" }, 403), request);
  }
  return photoCors(await readHealth(request), request);
}

export async function POST(request: NextRequest) {
  return photoCors(await analyzePhoto(request), request);
}

export function OPTIONS(request: NextRequest) {
  return photoPreflight(request);
}
