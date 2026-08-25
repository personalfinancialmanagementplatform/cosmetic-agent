import type {
  SkinReportResponse,
  SkinTrackingResponse
} from "@/types/skin-tracking";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class SkinTrackingApiError extends Error {
  constructor(
    readonly status: number,
    message: string
  ) {
    super(message);
    this.name = "SkinTrackingApiError";
  }
}

export async function sendSkinTrackingMessage(
  input: { message: string; sessionId: string },
  token?: string
): Promise<SkinTrackingResponse> {
  const response = await fetch(`${API_BASE}/api/skin-tracking/message`, {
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
  token?: string
): Promise<SkinReportResponse> {
  const params = new URLSearchParams({ period_days: String(periodDays) });
  const response = await fetch(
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
