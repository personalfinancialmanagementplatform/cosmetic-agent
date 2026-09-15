import { API_ORIGIN } from "@/lib/api-origin";

const API_BASE = API_ORIGIN;

function apiFetch(input: RequestInfo | URL, init: RequestInit = {}) {
  return fetch(input, { ...init, credentials: "include" });
}


/* =========================================================
   Frontend Quiz Types
========================================================= */

export type QuizOption = {
  id: string;
  label: string;
  description?: string;
};

export type QuizQuestion = {
  id: string;
  question: string;
  options: QuizOption[];
};

export type QuizAnswerMap =
  Record<string, string>;


/* =========================================================
   Backend Question Types
========================================================= */

type BackendQuizAnswer = {
  answer_id: string;
  label: string;
  description?: string;
};

type BackendQuizQuestion = {
  question_id: string;
  question: string;
  answers: BackendQuizAnswer[];
};

type QuizQuestionsResponse = {
  ok: boolean;
  questions: BackendQuizQuestion[];
};


/* =========================================================
   Submit Response
========================================================= */

export type QuizSubmitResponse = {
  ok: boolean;

  event_id?: string;
  event_mongo_id?: string;

  quiz_result_id?: string;
  quiz_result_mongo_id?: string;

  quiz_version?: string;

  primary_type?: string;
  secondary_type?: string;

  scores?: Record<
    string,
    number
  >;

  confidence?: number;
};


/* =========================================================
   Latest Quiz Result
========================================================= */

export type LatestQuizResult = {
  quiz_result_id?: string;

  quiz_version?: string;

  primary_type?: string;

  secondary_type?: string;

  scores?: Record<
    string,
    number
  >;

  confidence?: number;

  completed_at?: string | null;
};

export type LatestQuizResponse = {
  ok: boolean;

  has_completed: boolean;

  result:
    | LatestQuizResult
    | null;
};


/* =========================================================
   GET Quiz Questions

   GET /api/quiz/questions
========================================================= */

export async function getQuizQuestions(): Promise<
  QuizQuestion[]
> {
  const response = await apiFetch(
    `${API_BASE}/api/quiz/questions`,
    {
      method: "GET",
      cache: "no-store",
    }
  );

  if (!response.ok) {
    const text =
      await response.text();

    throw new Error(
      text ||
        `取得測驗題目失敗 (${response.status})`
    );
  }

  const data: QuizQuestionsResponse =
    await response.json();

  if (
    !data.ok ||
    !Array.isArray(
      data.questions
    )
  ) {
    throw new Error(
      "後端回傳的測驗題目格式不正確"
    );
  }

  /*
   * Backend
   *
   * question_id
   * answers
   * answer_id
   *
   * ↓
   *
   * Frontend
   *
   * id
   * options
   * id
   */

  return data.questions.map(
    (question) => ({
      id:
        question.question_id,

      question:
        question.question,

      options:
        question.answers.map(
          (answer) => ({
            id:
              answer.answer_id,

            label:
              answer.label,

            description:
              answer.description,
          })
        ),
    })
  );
}


/* =========================================================
   POST Quiz

   POST /api/quiz/submit
========================================================= */

export async function submitQuiz(
  userId: string,
  selectedAnswers: QuizAnswerMap,
  sessionId?: string,
  messageId?: string
): Promise<QuizSubmitResponse> {
  const response = await apiFetch(
    `${API_BASE}/api/quiz/submit`,
    {
      method: "POST",

      headers: {
        "Content-Type":
          "application/json",
      },

      body: JSON.stringify({
        user_id:
          userId,

        selected_answers:
          selectedAnswers,

        session_id:
          sessionId ?? null,

        message_id:
          messageId ?? null,
      }),
    }
  );

  if (!response.ok) {
    const text =
      await response.text();

    throw new Error(
      text ||
        `送出測驗失敗 (${response.status})`
    );
  }

  const data: QuizSubmitResponse =
    await response.json();

  if (!data.ok) {
    throw new Error(
      "測驗結果儲存失敗"
    );
  }

  return data;
}


/* =========================================================
   GET Latest Quiz

   GET /api/quiz/latest
========================================================= */

export async function getLatestQuizResult(
  userId: string
): Promise<LatestQuizResponse> {
  const response = await apiFetch(
    `${API_BASE}/api/quiz/latest?user_id=${encodeURIComponent(
      userId
    )}`,
    {
      method: "GET",
      cache: "no-store",
    }
  );

  if (!response.ok) {
    const text =
      await response.text();

    throw new Error(
      text ||
        `取得消費人格失敗 (${response.status})`
    );
  }

  const data: LatestQuizResponse =
    await response.json();

  if (!data.ok) {
    throw new Error(
      "無法取得消費人格資料"
    );
  }

  return data;
}

/* =========================================================
   Root Agent Chat + Profile/Checkin/SkinRecord（與 quiz 並存）
========================================================= */
import type { RootAgentResponse, RootRoute, ProfileForm, SkinRecordPayload } from "@/types";

const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK === "true";

export function classifyLocally(message: string): RootRoute {
  const text = message.toLowerCase();
  if (/產品|推薦|保濕|精華|乳液|防曬|化妝水|面膜|哪一款|找商品/.test(text)) return "product_search";
  if (/記錄|紀錄|今天|出油|乾燥|泛紅|下巴|臉頰|額頭|嚴重度/.test(text)) return "skin_record";
  if (/怎麼辦|諮詢|刺痛|發癢|過敏|脫皮|痘痘|粉刺|肌膚問題/.test(text)) return "skin_consult";
  return "clarify";
}

export type ChatHistoryMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
};


export type ConversationSummary = {
  conversation_id: string;
  title: string;
  created_at?: string;
  updated_at?: string;
};


/* =========================================================
   Conversation List

   GET /api/conversations
========================================================= */

export async function listConversations(
  userId: string,
): Promise<ConversationSummary[]> {
  if (USE_MOCK) {
    return [];
  }

  const params =
    new URLSearchParams({
      user_id:
        userId,
    });

  const response =
    await apiFetch(
      `${API_BASE}/api/conversations?${params.toString()}`,
      {
        method:
          "GET",

        cache:
          "no-store",
      },
    );

  if (!response.ok) {
    const body =
      await response.text();

    throw new Error(
      body
      || (
        "Conversation list failed: "
        + response.status
      ),
    );
  }

  const data =
    await response.json() as {
      ok?: boolean;
      conversations?:
        ConversationSummary[];
    };

  return Array.isArray(
    data.conversations,
  )
    ? data.conversations
    : [];
}


/* =========================================================
   Create Conversation

   POST /api/conversations
========================================================= */

export async function createConversation(
  userId: string,
): Promise<ConversationSummary> {
  if (USE_MOCK) {
    const conversationId =
      typeof crypto !==
        "undefined"
        && typeof crypto
          .randomUUID ===
          "function"
        ? crypto.randomUUID()
        : (
            "mock-"
            + Date.now()
          );

    return {
      conversation_id:
        conversationId,

      title:
        "新對話",

      created_at:
        new Date()
          .toISOString(),

      updated_at:
        new Date()
          .toISOString(),
    };
  }

  const response =
    await apiFetch(
      `${API_BASE}/api/conversations`,
      {
        method:
          "POST",

        headers: {
          "Content-Type":
            "application/json",
        },

        body:
          JSON.stringify({
            user_id:
              userId,
          }),
      },
    );

  if (!response.ok) {
    const body =
      await response.text();

    throw new Error(
      body
      || (
        "Create conversation failed: "
        + response.status
      ),
    );
  }

  const data =
    await response.json() as {
      ok?: boolean;
      conversation?:
        ConversationSummary;
    };

  if (
    !data.conversation
    || !data.conversation
      .conversation_id
  ) {
    throw new Error(
      "後端沒有回傳 conversation_id",
    );
  }

  return data.conversation;
}


/* =========================================================
   Delete Conversation

   DELETE /api/conversations/{conversation_id}
========================================================= */

export async function deleteConversation(
  userId: string,
  conversationId: string,
): Promise<void> {
  if (USE_MOCK) {
    return;
  }

  const normalizedUserId =
    (
      userId
      || ""
    ).trim();

  const normalizedConversationId =
    (
      conversationId
      || ""
    ).trim();

  if (!normalizedUserId) {
    throw new Error(
      "缺少登入 user_id",
    );
  }

  if (!normalizedConversationId) {
    throw new Error(
      "缺少 conversation_id",
    );
  }

  const params =
    new URLSearchParams({
      user_id:
        normalizedUserId,
    });

  const response =
    await apiFetch(
      `${API_BASE}/api/conversations/${
        encodeURIComponent(
          normalizedConversationId,
        )
      }?${params.toString()}`,
      {
        method:
          "DELETE",
      },
    );

  if (!response.ok) {
    const body =
      await response.text();

    throw new Error(
      body
      || (
        "Delete conversation failed: "
        + response.status
      ),
    );
  }
}


/* =========================================================
   Get Chat History

   GET /api/chat/history
========================================================= */

export async function getChatHistory(
  userId: string,
  conversationId:
    string = "default",
  lastn = 100,
): Promise<ChatHistoryMessage[]> {
  if (USE_MOCK) {
    return [];
  }

  const params =
    new URLSearchParams({
      user_id:
        userId,

      conversation_id:
        conversationId
        || "default",

      lastn:
        String(lastn),
    });

  const response =
    await apiFetch(
      `${API_BASE}/api/chat/history?${params.toString()}`,
      {
        method:
          "GET",

        cache:
          "no-store",
      },
    );

  if (!response.ok) {
    const body =
      await response.text();

    throw new Error(
      body
      || (
        "Chat history failed: "
        + response.status
      ),
    );
  }

  const data =
    await response.json() as {
      ok?: boolean;
      user_id?: string;
      conversation_id?: string;
      messages?:
        ChatHistoryMessage[];
    };

  return Array.isArray(
    data.messages,
  )
    ? data.messages
    : [];
}


/* =========================================================
   Send Root Agent Message

   POST /api/chat/message
========================================================= */

export async function sendRootMessage(
  input: {
    message: string;
    userId: string;
    conversationId?:
      string;
    flow?: string;
    token?: string;
  },
): Promise<RootAgentResponse> {
  const conversationId =
    (
      input.conversationId
      || "default"
    ).trim()
    || "default";

  if (USE_MOCK) {
    await new Promise(
      resolve =>
        setTimeout(
          resolve,
          420,
        ),
    );

    return {
      route:
        classifyLocally(
          input.message,
        ),

      sessionId:
        conversationId,

      reply:
        "（mock）",
    };
  }

  const response =
    await apiFetch(
      `${API_BASE}/api/chat/message`,
      {
        method:
          "POST",
      keepalive: true,

        headers: {
          "Content-Type":
            "application/json",

          ...(
            input.token
              ? {
                  Authorization:
                    `Bearer ${input.token}`,
                }
              : {}
          ),
        },

        body:
          JSON.stringify({
            message:
              input.message,

            user_id:
              input.userId,

            conversation_id:
              conversationId,

            flow:
              input.flow,
          }),
      },
    );

  if (!response.ok) {
    const body =
      await response.text();

    throw new Error(
      body
      || (
        "Root Agent request failed: "
        + response.status
      ),
    );
  }

  const data = (await response.json()) as RootAgentResponse;

  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("blink-conversations-updated"));
  }

  return data;
}


/* =========================================================
   Clear One Conversation

   POST /api/v1/session/clear
========================================================= */

export async function clearSession(
  userId: string,
  conversationId:
    string = "default",
): Promise<void> {
  if (USE_MOCK) {
    return;
  }

  const params =
    new URLSearchParams({
      user_id:
        userId,

      conversation_id:
        conversationId
        || "default",
    });

  const response =
    await apiFetch(
      `${API_BASE}/api/v1/session/clear?${params.toString()}`,
      {
        method:
          "POST",
      },
    );

  if (!response.ok) {
    const body =
      await response.text();

    throw new Error(
      body
      || (
        "Clear session failed: "
        + response.status
      ),
    );
  }
}


export async function saveProfile(
  profile: ProfileForm,
  userId: string,
  token?: string,
): Promise<void> {
  if (!userId.trim()) {
    throw new Error("Profile save failed: missing user id");
  }

  if (USE_MOCK) {
    await new Promise((resolve) => setTimeout(resolve, 280));
    return;
  }

  const response = await apiFetch(`${API_BASE}/api/user/profile`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      ...profile,
      birthday: profile.birthday || undefined,
      user_id: userId.trim(),
    }),
  });

  if (!response.ok) {
    let message = `儲存基本資料失敗 (${response.status})`;
    try {
      const data = (await response.json()) as { detail?: string };
      message = data.detail || message;
    } catch {
      // Keep the status-based message when the response is not JSON.
    }
    throw new Error(message);
  }
}

export async function getProfile(
  userId: string,
): Promise<Partial<ProfileForm>> {
  if (!userId.trim()) {
    throw new Error("無法讀取基本資料：缺少會員識別碼");
  }

  const response = await apiFetch(
    `${API_BASE}/api/v1/profile?user_id=${encodeURIComponent(userId.trim())}`,
    {
      method: "GET",
      cache: "no-store",
    },
  );

  if (!response.ok) {
    let message = `讀取基本資料失敗 (${response.status})`;
    try {
      const data = (await response.json()) as { detail?: string };
      message = data.detail || message;
    } catch {
      // Keep the status-based message when the response is not JSON.
    }
    throw new Error(message);
  }

  const data = (await response.json()) as {
    ok?: boolean;
    profile?: Partial<ProfileForm>;
  };
  return data.profile || {};
}

export async function submitDailyCheckin(token?: string): Promise<{ points: number }> {
  if (USE_MOCK) { await new Promise((r) => setTimeout(r, 260)); return { points: 10 }; }
  const response = await apiFetch(`${API_BASE}/api/checkin`, {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  });
  if (!response.ok) throw new Error(`Check-in failed: ${response.status}`);
  return (await response.json()) as { points: number };
}

export async function saveSkinRecord(payload: SkinRecordPayload, token?: string): Promise<void> {
  if (USE_MOCK) { await new Promise((r) => setTimeout(r, 360)); return; }
  const response = await apiFetch(`${API_BASE}/api/skin-records/frontend`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(`Skin record failed: ${response.status}`);
}
