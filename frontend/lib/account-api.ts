import {
  API_ORIGIN,
  browserMemberAuthBase,
  browserMemberAuthUrl,
} from "@/lib/api-origin";

import { fetchWithBodyDeadline } from "@/lib/fetch-with-body-deadline";

const DIRECT_API_BASE = API_ORIGIN;
const ACCOUNT_TIMEOUT_MS = 15_000;

function accountApiBase(): string {
  return browserMemberAuthBase();
}

export type AuthProvider = "google" | "line";

export type AccountSecurityState = {
  user_id: string;
  username: string;
  display_name: string | null;
  email: string | null;
  email_verified: boolean;
  password_set: boolean;
  providers: AuthProvider[];
  auth_method: string;
  username_changed_at: string | null;
  username_change_available_at: string | null;
};

export type PasswordResetRequestResult = {
  ok: true;
  challenge_id: string;
  masked_email: string;
};

export type PublicPasswordRecoveryRequestResult = {
  ok: true;
  request_id: string;
  expires_in_seconds: number;
};

export type PublicPasswordRecoveryConfirmResult = {
  ok: true;
  user_id: string;
};

async function readError(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: unknown };
    const safeMessages = new Set([
      "Email 格式不正確",
      "驗證碼已失效，請重新取得",
      "驗證碼不正確",
      "這個會員帳號已被使用",
      "此 Email 已註冊，請直接登入或使用忘記密碼",
      "請輸入 4–20 個字元，只能使用小寫英文字母、數字、句點與底線",
      "會員帳號不能以句點開頭或結尾",
      "會員帳號不能包含連續句點",
      "會員密碼須為 8–72 個字元",
      "會員密碼至少需要一個英文字母",
      "會員密碼至少需要一個數字",
      "帳號需要已驗證的 Email 才能重設密碼",
    ]);
    if (typeof data.detail === "string" && safeMessages.has(data.detail))
      return data.detail;
    if (response.status === 429) return "嘗試次數過多，請稍後再試";
    if (response.status === 401) return "登入已失效，請重新登入";
    if (response.status >= 500) return "服務暫時無法使用，請稍後再試";
    return "操作失敗，請檢查輸入內容後再試";
  } catch {
    return "操作失敗，請稍後再試";
  }
}

async function accountRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetchWithBodyDeadline(
    `${accountApiBase()}${path}`,
    {
      ...init,
      credentials: "include",
      headers: {
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
    },
    { timeoutMs: ACCOUNT_TIMEOUT_MS },
  );

  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return (await response.json()) as T;
}

async function publicAuthRequest<T>(
  path: string,
  body: Record<string, string>,
): Promise<T> {
  const response = await fetchWithBodyDeadline(
    `${DIRECT_API_BASE}${path}`,
    {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
    { timeoutMs: ACCOUNT_TIMEOUT_MS },
  );

  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return (await response.json()) as T;
}

export function requestEmailRegistration(email: string): Promise<{
  ok: true;
  request_id: string;
  expires_in_seconds: number;
}> {
  return accountRequest("/password/register/request", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function confirmEmailRegistration(
  requestId: string,
  code: string,
  username: string,
  password: string,
): Promise<{ ok: true; user_id: string; username: string; email: string }> {
  return accountRequest("/password/register/confirm", {
    method: "POST",
    body: JSON.stringify({ request_id: requestId, code, username, password }),
  });
}

export function requestPublicPasswordRecovery(
  email: string,
): Promise<PublicPasswordRecoveryRequestResult> {
  return publicAuthRequest<PublicPasswordRecoveryRequestResult>(
    "/api/auth/password/recovery/request",
    { email },
  );
}

export function confirmPublicPasswordRecovery(
  requestId: string,
  code: string,
  newPassword: string,
): Promise<PublicPasswordRecoveryConfirmResult> {
  return publicAuthRequest<PublicPasswordRecoveryConfirmResult>(
    "/api/auth/password/recovery/confirm",
    {
      request_id: requestId,
      code,
      new_password: newPassword,
    },
  );
}

export function getAccountSecurity(): Promise<AccountSecurityState> {
  return accountRequest<AccountSecurityState>("/session");
}

export function changeAccountUsername(
  username: string,
): Promise<AccountSecurityState> {
  return accountRequest<AccountSecurityState>("/username", {
    method: "PATCH",
    body: JSON.stringify({ username }),
  });
}

export function unlinkAccountProvider(
  provider: AuthProvider,
): Promise<AccountSecurityState> {
  return accountRequest<AccountSecurityState>(`/providers/${provider}`, {
    method: "DELETE",
  });
}

export function setInitialPassword(newPassword: string): Promise<void> {
  return accountRequest<void>("/password/set", {
    method: "POST",
    body: JSON.stringify({ new_password: newPassword }),
  });
}

export function changeAccountPassword(
  currentPassword: string,
  newPassword: string,
): Promise<void> {
  return accountRequest<void>("/password/change", {
    method: "POST",
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  });
}

export function verifyCurrentPassword(currentPassword: string): Promise<void> {
  return accountRequest<void>("/password/verify", {
    method: "POST",
    body: JSON.stringify({ current_password: currentPassword }),
  });
}

export function getProviderLinkUrl(provider: AuthProvider): string {
  return `${browserMemberAuthUrl(`/${provider}/login`)}?mode=link`;
}

export function requestPasswordResetCode(): Promise<PasswordResetRequestResult> {
  return accountRequest<PasswordResetRequestResult>("/password/reset/request", {
    method: "POST",
  });
}

export function confirmPasswordReset(
  challengeId: string,
  code: string,
  newPassword: string,
): Promise<void> {
  return accountRequest<void>("/password/reset/confirm", {
    method: "POST",
    body: JSON.stringify({
      challenge_id: challengeId,
      code,
      new_password: newPassword,
    }),
  });
}
