import type {
  SkinRecommendationsResponse,
  SkinReportResponse,
  SkinTrackingResponse
} from "@/types/skin-tracking";

import { API_ORIGIN } from "@/lib/api-origin";

const API_BASE = API_ORIGIN;

function apiFetch(input: RequestInfo | URL, init: RequestInit = {}) {
  return fetch(input, { ...init, credentials: "include" });
}

export class SkinTrackingApiError extends Error {
  constructor(
    readonly status: number,
    message: string
  ) {
    super(message);
    this.name = "SkinTrackingApiError";
  }
}

const REPORT_REQUEST_TIMEOUT_MS = 30_000;

async function reportFetch(
  input: RequestInfo | URL,
  init: RequestInit = {}
): Promise<Response> {
  const controller = new AbortController();
  const timeout = setTimeout(
    () => controller.abort(),
    REPORT_REQUEST_TIMEOUT_MS
  );

  try {
    return await apiFetch(input, { ...init, signal: controller.signal });
  } catch (error) {
    if (controller.signal.aborted) {
      throw new SkinTrackingApiError(
        408,
        "Skin report request timed out"
      );
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

export async function sendSkinTrackingMessage(
  input: { message: string; sessionId: string },
  token?: string
): Promise<SkinTrackingResponse> {
  const response = await apiFetch(`${API_BASE}/api/skin-tracking/message`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    },
    body: JSON.stringify({
      message: input.message,
      session_id: input.sessionId
    })
  });
  if (!response.ok) {
    throw new SkinTrackingApiError(
      response.status,
      `Skin Tracking request failed: ${response.status}`
    );
  }
  return (await response.json()) as SkinTrackingResponse;
}

export async function getCurrentSkinReport(
  periodDays = 14,
  token?: string,
  userId?: string
): Promise<SkinReportResponse> {
  const params = new URLSearchParams({ period_days: String(periodDays) });
  if (userId?.trim()) params.set("user_id", userId.trim());
  const response = await reportFetch(
    `${API_BASE}/api/skin-tracking/reports/current?${params.toString()}`,
    {
      method: "GET",
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      cache: "no-store"
    }
  );
  if (!response.ok) {
    throw new SkinTrackingApiError(
      response.status,
      `Skin report request failed: ${response.status}`
    );
  }
  return (await response.json()) as SkinReportResponse;
}

export async function getSkinReportRecommendations(
  periodDays = 14,
  limit = 3,
  token?: string,
  userId?: string,
  dateRange?: { from: string; to: string }
): Promise<SkinRecommendationsResponse> {
  const params = new URLSearchParams({
    period_days: String(periodDays),
    limit: String(limit)
  });
  if (userId?.trim()) params.set("user_id", userId.trim());
  if (dateRange) {
    params.set("date_from", dateRange.from);
    params.set("date_to", dateRange.to);
  }
  const response = await reportFetch(
    `${API_BASE}/api/skin-tracking/reports/recommendations?${params.toString()}`,
    {
      method: "GET",
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      cache: "no-store"
    }
  );
  if (!response.ok) {
    throw new SkinTrackingApiError(
      response.status,
      `Skin recommendations request failed: ${response.status}`
    );
  }
  return (await response.json()) as SkinRecommendationsResponse;
}
