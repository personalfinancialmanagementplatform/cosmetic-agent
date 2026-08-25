"use client";

import {
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  useRouter,
} from "next/navigation";

import {
  PageHeader,
} from "@/components/PageHeader";

import {
  Icon,
} from "@/components/Icon";

import {
  saveProfile,
} from "@/lib/api";

import {
  bindUnsavedChangesGuard,
  readLocal,
  readSession,
  removeSession,
  writeLocal,
  writeSession,
} from "@/lib/storage";

import {
  getOrCreateCheckinUserId,
} from "@/lib/checkin-api";

import {
  getLatestQuizResult,
  type LatestQuizResult,
} from "@/lib/quiz-api";

import type {
  ProfileForm,
} from "@/types";


/* =========================================================
   Storage Keys
========================================================= */

const LOGIN_USER_ID_KEY =
  "blink_user_id";

const DISPLAY_NAME_KEY =
  "blink_display_name";

const AUTH_PROVIDER_KEY =
  "blink_auth_provider";


/* =========================================================
   Options
========================================================= */

const skinTypes = [
  "油性肌",
  "乾性肌",
  "中性肌",
  "混合肌",
];


const allergenOptions = [
  "酒精",
  "香料",
  "水楊酸",
  "果酸",
];


/* =========================================================
   Customer Type Display
========================================================= */

const customerTypeLabels:
Record<string, string> = {
  hesitant_decision_maker:
    "猶豫決策型",

  ingredient_researcher:
    "成分研究型",

  price_sensitive:
    "價格敏感型",

  review_dependent:
    "評價依賴型",

  brand_oriented:
    "品牌導向型",

  explorer:
    "探索嘗鮮型",

  function_oriented:
    "功效導向型",

  impulse_buyer:
    "衝動購買型",
};


const customerTypeDescriptions:
Record<string, string> = {
  hesitant_decision_maker:
    "你通常會先蒐集資訊、比較差異，再做出購買決定。",

  ingredient_researcher:
    "你在選購保養品時，會特別關注成分與配方資訊。",

  price_sensitive:
    "你在選購商品時，會特別留意價格、折扣與整體 CP 值。",

  review_dependent:
    "你在購買前，通常會參考其他消費者的評價與使用心得。",

  brand_oriented:
    "你在選購商品時，較重視熟悉或信任的品牌。",

  explorer:
    "你喜歡探索新品，也願意嘗試不同品牌與產品。",

  function_oriented:
    "你挑選商品時，會優先考量實際功效是否符合需求。",

  impulse_buyer:
    "你在遇到喜歡或吸引你的商品時，通常會較快做出購買決定。",
};


/* =========================================================
   Empty Profile

   不再放：
   王小美
   女
   2004/10/20
   abcd@gmail.com

   避免把展示資料誤認成真正使用者資料。
========================================================= */

const initialProfile:
ProfileForm = {
  name:
    "",

  gender:
    "不透露",

  birthday:
    "",

  email:
    "",

  lineBound:
    false,

  skinType:
    "",

  allergens:
    [],

  otherAllergen:
    "",

  customerType:
    "",
};


/* =========================================================
   Allergen Helpers
========================================================= */

function parseAllergenInput(
  value: string,
): string[] {
  return value
    .split(
      /[、,，]/,
    )
    .map(
      (
        item,
      ) =>
        item.trim(),
    )
    .filter(
      Boolean,
    );
}


function commitAllergenDraft(
  profile: ProfileForm,
): ProfileForm {
  const newItems =
    parseAllergenInput(
      profile.otherAllergen,
    );


  if (
    newItems.length ===
    0
  ) {
    return {
      ...profile,

      otherAllergen:
        "",
    };
  }


  const mergedAllergens =
    Array.from(
      new Set([
        ...profile.allergens,
        ...newItems,
      ]),
    );


  return {
    ...profile,

    allergens:
      mergedAllergens,

    otherAllergen:
      "",
  };
}


/* =========================================================
   Page
========================================================= */

export default function ProfilePage() {
  const router =
    useRouter();


  const [
    profile,
    setProfile,
  ] =
    useState<ProfileForm>(
      initialProfile,
    );


  const [
    savedProfile,
    setSavedProfile,
  ] =
    useState<ProfileForm>(
      initialProfile,
    );


  const [
    saving,
    setSaving,
  ] =
    useState(
      false,
    );


  const [
    notice,
    setNotice,
  ] =
    useState(
      "",
    );


  /* =======================================================
     Current User
  ======================================================= */

  const [
    currentUserId,
    setCurrentUserId,
  ] =
    useState(
      "",
    );


  const [
    authProvider,
    setAuthProvider,
  ] =
    useState(
      "",
    );


  /* =======================================================
     Quiz State
  ======================================================= */

  const [
    latestQuiz,
    setLatestQuiz,
  ] =
    useState<
      LatestQuizResult |
      null
    >(
      null,
    );


  const [
    quizLoading,
    setQuizLoading,
  ] =
    useState(
      true,
    );


  const [
    quizLoadError,
    setQuizLoadError,
  ] =
    useState(
      "",
    );


  /* =======================================================
     Load Profile + Login Identity + Latest Quiz
  ======================================================= */

  useEffect(() => {
    let cancelled =
      false;


    async function loadPage() {
      /* ===================================================
         1. 取得目前真正使用中的 user_id

         已登入：
         → blink_user_id

         未登入：
         → guest
      =================================================== */

      const userId =
        getOrCreateCheckinUserId();


      if (
        !cancelled
      ) {
        setCurrentUserId(
          userId,
        );
      }


      /* ===================================================
         2. 取得登入方式
      =================================================== */

      const provider =
        readLocal<string>(
          AUTH_PROVIDER_KEY,
          "",
        );


      if (
        !cancelled
      ) {
        setAuthProvider(
          provider,
        );
      }


      /* ===================================================
         3. 每個 user 使用自己的 Profile key

         原本：
         blink-profile

         現在：
         blink-profile:user_xxx

         避免不同登入帳號共用一份 Profile。
      =================================================== */

      const profileStorageKey =
        `blink-profile:${userId}`;


      const storedProfile =
        readLocal<ProfileForm>(
          profileStorageKey,
          initialProfile,
        );


      /* ===================================================
         4. 讀取登入名稱

         LINE Login：
         blink_display_name

         未來 Google / email
         也使用相同 key。
      =================================================== */

      const displayName =
        readLocal<string>(
          DISPLAY_NAME_KEY,
          "",
        );


      /* ===================================================
         5. LINE 綁定狀態不是寫死

         provider === line
         → 已綁定
      =================================================== */

      const lineBound =
        provider ===
        "line";


      const mergedProfile:
      ProfileForm = {
        ...storedProfile,

        /*
         * 如果 Profile 本身還沒有姓名，
         * 才使用登入服務提供的名稱。
         *
         * 使用者後來自己改過姓名，
         * 不會每次重新被 LINE 名稱覆蓋。
         */
        name:
          storedProfile
            .name
            ?.trim()
            ? storedProfile.name
            : displayName,

        lineBound,
      };


      const profileDraftKey =
        `blink-profile-draft:${userId}`;

      const draftProfile =
        readSession<ProfileForm | null>(
          profileDraftKey,
          null,
        );

      if (
        !cancelled
      ) {
        setProfile(
          draftProfile ?? mergedProfile,
        );

        setSavedProfile(
          mergedProfile,
        );

        if (
          draftProfile
        ) {
          setNotice(
            "已恢復上次未儲存的草稿。",
          );
        }
      }


      /* ===================================================
         6. 最新 Quiz

         和 CustomerQuiz 使用完全相同 userId。
      =================================================== */

      try {
        setQuizLoading(
          true,
        );

        setQuizLoadError(
          "",
        );


        const response =
          await getLatestQuizResult(
            userId,
          );


        if (
          cancelled
        ) {
          return;
        }


        if (
          response.has_completed &&
          response.result
        ) {
          setLatestQuiz(
            response.result,
          );
        } else {
          setLatestQuiz(
            null,
          );
        }
      } catch (
        error
      ) {
        console.error(
          "Load latest quiz failed:",
          error,
        );


        if (
          !cancelled
        ) {
          setLatestQuiz(
            null,
          );


          setQuizLoadError(
            error instanceof
              Error
              ? error.message
              : "無法取得消費人格結果",
          );
        }
      } finally {
        if (
          !cancelled
        ) {
          setQuizLoading(
            false,
          );
        }
      }
    }


    void loadPage();


    return () => {
      cancelled =
        true;
    };
  }, []);

  const isDirty =
    useMemo(
      () =>
        JSON.stringify(
          profile,
        ) !==
        JSON.stringify(
          savedProfile,
        ),
      [
        profile,
        savedProfile,
      ],
    );

  useEffect(() => {
    if (
      !currentUserId
    ) {
      return;
    }

    const profileDraftKey =
      `blink-profile-draft:${currentUserId}`;

    if (
      isDirty
    ) {
      writeSession(
        profileDraftKey,
        profile,
      );
    } else {
      removeSession(
        profileDraftKey,
      );
    }
  }, [
    currentUserId,
    isDirty,
    profile,
  ]);

  useEffect(() => {
    if (
      !isDirty
    ) {
      return;
    }

    return bindUnsavedChangesGuard(
      "基本資料尚未儲存，確定要離開嗎？",
    );
  }, [
    isDirty,
  ]);


  /* =======================================================
     Profile Update
  ======================================================= */

  function update<
    K extends keyof ProfileForm
  >(
    key: K,
    value:
      ProfileForm[K],
  ) {
    setProfile(
      (
        current,
      ) => ({
        ...current,

        [key]:
          value,
      }),
    );


    setNotice(
      "",
    );
  }


  /* =======================================================
     Allergen
  ======================================================= */

  function toggleAllergen(
    value: string,
  ) {
    setProfile(
      (
        current,
      ) => {
        const exists =
          current
            .allergens
            .includes(
              value,
            );


        return {
          ...current,

          allergens:
            exists
              ? current
                  .allergens
                  .filter(
                    (
                      item,
                    ) =>
                      item !==
                      value,
                  )
              : [
                  ...current
                    .allergens,
                  value,
                ],
        };
      },
    );


    setNotice(
      "",
    );
  }


  function addOtherAllergen() {
    setProfile(
      (
        current,
      ) =>
        commitAllergenDraft(
          current,
        ),
    );


    setNotice(
      "",
    );
  }


  function handleAllergenKeyDown(
    event:
      React.KeyboardEvent<HTMLInputElement>,
  ) {
    if (
      event.key !==
      "Enter"
    ) {
      return;
    }


    event.preventDefault();


    addOtherAllergen();
  }


  const customAllergens =
    profile.allergens
      .filter(
        (
          item,
        ) =>
          !allergenOptions
            .includes(
              item,
            ),
      );


  /* =======================================================
     Save
  ======================================================= */

  async function handleSave() {
    if (
      saving
    ) {
      return;
    }


    const profileToSave =
      commitAllergenDraft(
        profile,
      );


    setProfile(
      profileToSave,
    );


    setSaving(
      true,
    );


    setNotice(
      "",
    );


    try {
      /*
       * 保留你目前既有 backend saveProfile。
       */
      await saveProfile(
        profileToSave,
      );


      /*
       * 每個 user 使用自己的 localStorage Profile。
       */

      const profileStorageKey =
        `blink-profile:${currentUserId}`;


      writeLocal(
        profileStorageKey,
        profileToSave,
      );


      /*
       * Sidebar 顯示名稱也同步更新。
       */

      if (
        profileToSave
          .name
          .trim()
      ) {
        writeLocal(
          DISPLAY_NAME_KEY,
          profileToSave.name.trim(),
        );


        window.dispatchEvent(
          new Event(
            "blink-auth-updated",
          ),
        );
      }


      setSavedProfile(
        profileToSave,
      );

      removeSession(
        `blink-profile-draft:${currentUserId}`,
      );


      setNotice(
        "資料已儲存完成 ♡",
      );
    } catch (
      error
    ) {
      console.error(
        "Profile save failed:",
        error,
      );


      setNotice(
        "儲存失敗，請稍後再試。",
      );
    } finally {
      setSaving(
        false,
      );
    }
  }


  /* =======================================================
     Cancel
  ======================================================= */

  function handleCancel() {
    setProfile(
      savedProfile,
    );

    removeSession(
      `blink-profile-draft:${currentUserId}`,
    );


    setNotice(
      "",
    );
  }


  /* =======================================================
     Quiz Display
  ======================================================= */

  const hasCompletedQuiz =
    Boolean(
      latestQuiz
        ?.primary_type,
    );


  const primaryType =
    latestQuiz
      ?.primary_type ??
    "";


  const customerTypeLabel =
    customerTypeLabels[
      primaryType
    ] ??
    primaryType;


  const customerTypeDescription =
    customerTypeDescriptions[
      primaryType
    ] ??
    (
      hasCompletedQuiz
        ? "BLINK AI 會依照你的消費偏好，提供更符合你的商品資訊與推薦方式。"
        : "完成小測驗，讓 BLINK AI 更了解你的購物習慣與偏好。"
    );


  /* =======================================================
     Start / Retake Quiz
  ======================================================= */

  function handleQuiz() {
    const mode =
      hasCompletedQuiz
        ? "retake"
        : "start";


    router.push(
      `/chat?flow=customer_quiz&source=profile&mode=${mode}`,
    );
  }


  /* =======================================================
     Auth Provider Text
  ======================================================= */

  const bindingLabel =
    authProvider ===
    "line"
      ? "LINE 已綁定"
      : authProvider ===
        "google"
        ? "Google 登入"
        : authProvider ===
          "email"
          ? "BLINK 帳號"
          : "尚未綁定";


  /* =======================================================
     Render
  ======================================================= */

  return (
    <div className="content-wrap profile-page">

      <PageHeader
        eyebrow="MY PROFILE"
        title="基本資料"
        description=""
      />


      {/* =========================
          基本資訊
      ========================== */}

      <section className="retro-frame profile-section">

        <span className="section-tab">
          基本資訊
        </span>


        <div className="form-grid">

          <label>

            <span>
              姓名
            </span>


            <input
              value={
                profile.name
              }
              onChange={(
                event,
              ) =>
                update(
                  "name",
                  event.target.value,
                )
              }
              placeholder="請輸入姓名"
            />

          </label>


          <label>

            <span>
              性別
            </span>


            <select
              value={
                profile.gender
              }
              onChange={(
                event,
              ) =>
                update(
                  "gender",
                  event.target.value,
                )
              }
            >

              <option>
                女
              </option>

              <option>
                男
              </option>

              <option>
                其他
              </option>

              <option>
                不透露
              </option>

            </select>

          </label>


          <label>

            <span>
              生日
            </span>


            <input
              type="date"
              value={
                profile.birthday
              }
              onChange={(
                event,
              ) =>
                update(
                  "birthday",
                  event.target.value,
                )
              }
            />

          </label>


          <label>

            <span>
              Email
            </span>


            <input
              type="email"
              value={
                profile.email
              }
              onChange={(
                event,
              ) =>
                update(
                  "email",
                  event.target.value,
                )
              }
              placeholder="name@example.com"
            />

          </label>


          {/* =========================
              登入 / 綁定方式
          ========================== */}

          <div className="form-row">

            <span>
              帳號綁定
            </span>


            <div
              className={
                `binding-status ${
                  authProvider
                    ? "bound"
                    : ""
                }`
              }
            >

              <Icon
                name={
                  authProvider
                    ? "check"
                    : "lock"
                }
              />


              {bindingLabel}

            </div>

          </div>

        </div>

      </section>


      {/* =========================
          肌膚資訊
      ========================== */}

      <section className="retro-frame profile-section">

        <span className="section-tab lavender">
          肌膚資訊
        </span>


        <div className="choice-row">

          <strong>
            目前膚質
          </strong>


          <div className="choice-list">

            {skinTypes.map(
              (
                item,
              ) => (

                <button
                  key={
                    item
                  }
                  type="button"
                  className={
                    profile.skinType ===
                    item
                      ? "selected"
                      : ""
                  }
                  onClick={() =>
                    update(
                      "skinType",
                      item,
                    )
                  }
                >
                  {item}
                </button>

              ),
            )}

          </div>

        </div>


        <div className="choice-row align-start">

          <strong>
            過敏原
          </strong>


          <div className="allergen-area">

            <div className="choice-list">

              {allergenOptions.map(
                (
                  item,
                ) => (

                  <button
                    key={
                      item
                    }
                    type="button"
                    className={
                      profile
                        .allergens
                        .includes(
                          item,
                        )
                        ? "selected"
                        : ""
                    }
                    onClick={() =>
                      toggleAllergen(
                        item,
                      )
                    }
                  >
                    {item}
                  </button>

                ),
              )}


              {customAllergens.map(
                (
                  item,
                ) => (

                  <button
                    key={
                      item
                    }
                    type="button"
                    className="selected"
                    title="點擊即可移除此過敏原"
                    onClick={() =>
                      toggleAllergen(
                        item,
                      )
                    }
                  >
                    {item}
                  </button>

                ),
              )}

            </div>


            <div className="allergen-input-wrap">

              <input
                value={
                  profile.otherAllergen
                }
                onChange={(
                  event,
                ) =>
                  update(
                    "otherAllergen",
                    event.target.value,
                  )
                }
                onKeyDown={
                  handleAllergenKeyDown
                }
                placeholder="其他過敏原，輸入後按 Enter 新增"
                aria-label="輸入其他過敏原"
              />

            </div>

          </div>

        </div>

      </section>


      {/* =========================
          消費人格
      ========================== */}

      <section className="retro-frame personality-card">

        <span
          className="personality-emblem"
          aria-hidden="true"
        >
          <span>
            {quizLoading
              ? "…"
              : hasCompletedQuiz
                ? "★"
                : "?"}
          </span>
        </span>


        <div className="personality-copy">

          <small>
            你的消費人格
          </small>


          <h2>
            {quizLoading
              ? "讀取中…"
              : hasCompletedQuiz
                ? customerTypeLabel
                : "尚未測驗"}
          </h2>


          <p>
            {quizLoading
              ? "正在讀取消費人格資料…"
              : customerTypeDescription}
          </p>


          {quizLoadError ? (
            <small>
              暫時無法取得最新測驗結果
            </small>
          ) : null}

        </div>


        <button
          type="button"
          className="outline-button personality-retest-button"
          onClick={
            handleQuiz
          }
          disabled={
            quizLoading
          }
        >

          <Icon
            name="refresh"
          />


          {hasCompletedQuiz
            ? "重新測驗"
            : "開始測驗"}

        </button>

      </section>


      {/* =========================
          底部操作
      ========================== */}

      <div className="page-actions profile-page-actions">

        {notice ? (

          <span className="save-notice">
            {notice}
          </span>

        ) : null}


        <button
          type="button"
          className="ghost-button"
          onClick={
            handleCancel
          }
          disabled={
            saving
          }
        >
          取消
        </button>


        <button
          type="button"
          className="glossy-primary"
          onClick={
            handleSave
          }
          disabled={
            saving
          }
        >
          {saving
            ? "儲存中…"
            : "儲存變更"}
        </button>

      </div>

    </div>
  );
}