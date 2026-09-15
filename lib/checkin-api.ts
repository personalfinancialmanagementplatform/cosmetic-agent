import {
  readLocal,
} from "@/lib/storage";
import { API_ORIGIN } from "@/lib/api-origin";


/* =========================================================
   API
========================================================= */

const API_BASE_URL = API_ORIGIN;

function apiFetch(input: RequestInfo | URL, init: RequestInit = {}) {
  return fetch(input, { ...init, credentials: "include" });
}


/* =========================================================
   User ID Keys
========================================================= */

/*
 * 正式登入後的使用者 ID。
 *
 * LINE / Google / 一般帳號
 * 最後都應該統一寫到這個 key。
 */
const LOGIN_USER_ID_KEY =
  "blink_user_id";


/*
 * 未登入訪客使用。
 *
 * 這個 key 保留原本名稱，
 * 避免舊的 Check-in / Quiz
 * guest identity 突然失效。
 */
const CHECKIN_USER_ID_KEY =
  "blink-checkin-user-id";


/* =========================================================
   Types
========================================================= */

export type CheckinEntry = {
  day_number: number;

  date:
    | string
    | null;

  checked_in_at:
    | string
    | null;

  points_earned: number;
};


export type CheckinStatus = {
  ok: boolean;

  user_id: string;

  timezone: string;

  today: string;

  points: number;

  total_checkins: number;

  current_cycle: number;

  completed_days:
    number[];

  completed_count:
    number;

  current_cycle_checkins:
    CheckinEntry[];

  today_checked_in:
    boolean;

  can_check_in:
    boolean;

  cycle_completed:
    boolean;

  next_day:
    | number
    | null;

  beauty_unlocked:
    boolean;

  doctor_unlocked:
    boolean;

  beauty_remaining:
    number;

  doctor_remaining:
    number;

  last_checkin_at:
    | string
    | null;
};


export type DailyCheckinResponse = {
  ok: boolean;

  already: boolean;

  message: string;

  checkin:
    | {
        user_id:
          string;

        date:
          string;

        created_at:
          string;

        checked_in_at:
          string;

        timezone:
          string;

        points_earned:
          number;

        cycle_number:
          number;

        day_number:
          number;
      }
    | null;

  status:
    CheckinStatus;
};


export type CheckinHistoryEntry = {
  cycle_number:
    number;

  day_number:
    number;

  date:
    | string
    | null;

  checked_in_at:
    | string
    | null;

  timezone:
    string;

  points_earned:
    number;
};


export type CheckinHistoryResponse = {
  ok:
    boolean;

  user_id:
    string;

  count:
    number;

  history:
    CheckinHistoryEntry[];
};


export type DailyContent = {
  id: string;
  content_type:
    | "beauty_tip"
    | "dermatologist_faq";
  title: string;
  summary: string;
  source_name: string | null;
  source_url: string | null;
  source_published_at: string | null;
  published_at: string | null;
};


export type DailyContentsResponse = {
  ok: boolean;
  date: string;
  contents: {
    beauty_tip: DailyContent;
    dermatologist_faq: DailyContent;
  };
};


/* =========================================================
   Logged-in User
========================================================= */

/*
 * LoginPage / LINE Login Success
 * 都是透過 writeLocal() 儲存 blink_user_id。
 *
 * 所以這裡也使用 readLocal() 讀取，
 * 避免直接 localStorage.getItem()
 * 拿到 JSON stringify 後的引號。
 */

function getLoggedInUserId():
string {
  if (
    typeof window ===
    "undefined"
  ) {
    return "";
  }


  const storedUserId =
    readLocal<string>(
      LOGIN_USER_ID_KEY,
      "",
    );


  if (
    typeof storedUserId !==
    "string"
  ) {
    return "";
  }


  return (
    storedUserId.trim()
  );
}


/* =========================================================
   Guest Check-in User
========================================================= */

/*
 * 讀取既有的 guest ID。
 *
 * 原本 blink-checkin-user-id
 * 是直接使用：
 *
 * localStorage.setItem(...)
 *
 * 所以這裡繼續相容舊格式。
 */

function getExistingGuestUserId():
string {
  if (
    typeof window ===
    "undefined"
  ) {
    return "";
  }


  const rawValue =
    window.localStorage
      .getItem(
        CHECKIN_USER_ID_KEY,
      )
      ?.trim() ??
    "";


  if (
    !rawValue
  ) {
    return "";
  }


  /*
   * 正常舊資料會直接是：
   *
   * guest-xxxx
   *
   * 但如果未來有人用
   * JSON.stringify 儲存，
   * 這裡也能相容：
   *
   * "guest-xxxx"
   */

  try {
    const parsed =
      JSON.parse(
        rawValue,
      );


    if (
      typeof parsed ===
      "string"
    ) {
      return (
        parsed.trim()
      );
    }
  } catch {
    /*
     * 不是 JSON 很正常，
     * 代表是原本的 raw string。
     */
  }


  return rawValue;
}


/* =========================================================
   Create Guest User ID
========================================================= */

function createGuestUserId():
string {
  if (
    typeof window ===
    "undefined"
  ) {
    return "anonymous";
  }


  const randomPart =
    typeof window.crypto
      .randomUUID ===
      "function"
      ? window.crypto
          .randomUUID()
      : [
          Date.now()
            .toString(
              36,
            ),

          Math.random()
            .toString(
              36,
            )
            .slice(
              2,
            ),
        ].join(
          "-",
        );


  const newUserId =
    `guest-${randomPart}`;


  window.localStorage
    .setItem(
      CHECKIN_USER_ID_KEY,
      newUserId,
    );


  return newUserId;
}


/* =========================================================
   Current User ID

   IMPORTANT

   Check-in
   CustomerQuiz
   Profile Quiz

   三者都使用這個函式。

   優先順序：

   1. blink_user_id
      → LINE / Google / 一般登入

   2. blink-checkin-user-id
      → 未登入 Guest

   3. 都沒有
      → 建立新的 Guest ID
========================================================= */

export function getOrCreateCheckinUserId():
string {
  if (
    typeof window ===
    "undefined"
  ) {
    return "anonymous";
  }


  /* =====================================================
     1. 已登入
  ===================================================== */

  const loggedInUserId =
    getLoggedInUserId();


  if (
    loggedInUserId
  ) {
    return loggedInUserId;
  }


  /* =====================================================
     2. 未登入，但已有 Guest
  ===================================================== */

  const existingGuestUserId =
    getExistingGuestUserId();


  if (
    existingGuestUserId
  ) {
    return (
      existingGuestUserId
    );
  }


  /* =====================================================
     3. 第一次訪客
  ===================================================== */

  return (
    createGuestUserId()
  );
}


/* =========================================================
   Error Helper
========================================================= */

async function getErrorMessage(
  response: Response,
  fallback: string,
): Promise<string> {
  try {
    const body =
      await response.json();


    if (
      typeof body?.detail ===
      "string"
    ) {
      return body.detail;
    }
  } catch {
    // ignore
  }


  return fallback;
}


/* =========================================================
   GET Status
========================================================= */

export async function getCheckinStatus(
  userId: string,
): Promise<CheckinStatus> {
  const params =
    new URLSearchParams({
      user_id:
        userId,
    });


  const response =
    await apiFetch(
      `${API_BASE_URL}/api/checkin/status?${params.toString()}`,
      {
        method:
          "GET",

        cache:
          "no-store",
      },
    );


  if (
    !response.ok
  ) {
    throw new Error(
      await getErrorMessage(
        response,
        "取得簽到狀態失敗",
      ),
    );
  }


  return response.json();
}


/* =========================================================
   GET Reviewed Daily Content
========================================================= */

export async function getDailyContents(): Promise<
  DailyContentsResponse
> {
  const response = await apiFetch(
    `${API_BASE_URL}/api/daily-contents`,
    {
      method: "GET",
      cache: "no-store",
    },
  );

  if (!response.ok) {
    throw new Error(
      await getErrorMessage(
        response,
        "取得每日內容失敗",
      ),
    );
  }

  return response.json();
}


/* =========================================================
   POST Check-in
========================================================= */

export async function submitDailyCheckin(
  userId: string,
): Promise<DailyCheckinResponse> {
  const params =
    new URLSearchParams({
      user_id:
        userId,
    });


  const response =
    await apiFetch(
      `${API_BASE_URL}/api/checkin?${params.toString()}`,
      {
        method:
          "POST",
      },
    );


  if (
    !response.ok
  ) {
    throw new Error(
      await getErrorMessage(
        response,
        "每日簽到失敗",
      ),
    );
  }


  return response.json();
}


/* =========================================================
   GET History
========================================================= */

export async function getCheckinHistory(
  userId: string,
): Promise<CheckinHistoryResponse> {
  const params =
    new URLSearchParams({
      user_id:
        userId,
    });


  const response =
    await apiFetch(
      `${API_BASE_URL}/api/checkin/history?${params.toString()}`,
      {
        method:
          "GET",

        cache:
          "no-store",
      },
    );


  if (
    !response.ok
  ) {
    throw new Error(
      await getErrorMessage(
        response,
        "取得簽到紀錄失敗",
      ),
    );
  }


  return response.json();
}
