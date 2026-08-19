import type {
  ProfileForm,
  RootAgentResponse,
  RootRoute,
  SkinReportResponse,
  SkinTrackingResponse
} from "@/types";

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/$/, "");
const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK !== "false";

function classifyLocally(message: string): RootRoute {
  const text = message.toLowerCase();

  if (/產品|推薦|保濕|精華|乳液|防曬|化妝水|面膜|哪一款|找商品/.test(text)) {
    return "product_search";
  }
  if (/記錄|紀錄|今天|出油|乾燥|泛紅|下巴|臉頰|額頭|嚴重度/.test(text)) {
    return "skin_record";
  }
  if (/怎麼辦|諮詢|刺痛|發癢|過敏|脫皮|痘痘|粉刺|肌膚問題/.test(text)) {
    return "skin_consult";
  }
  return "clarify";
}

export async function sendRootMessage(input: {
  message: string;
  sessionId: string;
  token?: string;
}): Promise<RootAgentResponse> {
  if (USE_MOCK) {
    await new Promise((resolve) => setTimeout(resolve, 420));
    const route = classifyLocally(input.message);
    return {
      route,
      sessionId: input.sessionId,
      reply:
        route === "clarify"
          ? "想先確認一下：你目前是想找產品、記錄今天的膚況，還是詢問肌膚問題呢？"
          : "已經幫你整理好需求，接下來會帶你進入對應流程。"
    };
  }

  const response = await fetch(`${API_BASE}/api/chat/message`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(input.token ? { Authorization: `Bearer ${input.token}` } : {})
    },
    body: JSON.stringify({
      message: input.message,
      session_id: input.sessionId
    })
  });

  if (!response.ok) {
    throw new Error(`Root Agent request failed: ${response.status}`);
  }
  return (await response.json()) as RootAgentResponse;
}

export async function saveProfile(profile: ProfileForm, token?: string): Promise<void> {
  if (USE_MOCK) {
    await new Promise((resolve) => setTimeout(resolve, 280));
    return;
  }

  const response = await fetch(`${API_BASE}/api/user/profile`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    },
    body: JSON.stringify(profile)
  });
  if (!response.ok) throw new Error(`Profile save failed: ${response.status}`);
}

export async function submitDailyCheckin(token?: string): Promise<{ points: number }> {
  if (USE_MOCK) {
    await new Promise((resolve) => setTimeout(resolve, 260));
    return { points: 10 };
  }

  const response = await fetch(`${API_BASE}/api/checkin`, {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : undefined
  });
  if (!response.ok) throw new Error(`Check-in failed: ${response.status}`);
  return (await response.json()) as { points: number };
}

export class ApiRequestError extends Error {
  constructor(
    readonly status: number,
    message: string
  ) {
    super(message);
    this.name = "ApiRequestError";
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
    throw new ApiRequestError(response.status, `Skin Tracking request failed: ${response.status}`);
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
    throw new ApiRequestError(response.status, `Skin report request failed: ${response.status}`);
  }
  return (await response.json()) as SkinReportResponse;
}
