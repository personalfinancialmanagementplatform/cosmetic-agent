"use client";

import {
  useEffect,
  useRef,
  useState,
} from "react";

import {
  useRouter,
} from "next/navigation";

import {
  PageHeader,
} from "@/components/PageHeader";

import {
  getCheckinStatus,
  getOrCreateCheckinUserId,
  submitDailyCheckin,
  type CheckinStatus,
} from "@/lib/checkin-api";

import {
  readLocal,
  writeLocal,
} from "@/lib/storage";


const TOTAL_DAYS = 14;

const CHECKIN_CACHE_PREFIX =
  "blink-checkin-status:";


function getCheckinCacheKey(
  userId: string
) {
  return `${CHECKIN_CACHE_PREFIX}${userId}`;
}


function isStatusForUser(
  value: CheckinStatus | null,
  userId: string
): value is CheckinStatus {
  return value?.user_id === userId;
}

const BEAUTY_UNLOCK_DAY = 5;

const DOCTOR_UNLOCK_DAY = 7;


type ToastState = {
  visible: boolean;

  message: string;
};


/* =========================================================
   Beauty Icon
   ========================================================= */

function BeautyCompactIcon() {
  return (
    <svg
      viewBox="0 0 64 64"
      aria-hidden="true"
      className="reward-svg"
    >
      <path
        d="M17 28c0-8.5 6.9-15.4 15.4-15.4S47.8 19.5 47.8 28 40.9 43.4 32.4 43.4 17 36.5 17 28Z"
        fill="none"
        stroke="currentColor"
        strokeWidth="3.4"
      />

      <path
        d="M13.5 45.5c8.3-6.5 28.1-7 37.2-.8"
        fill="none"
        stroke="currentColor"
        strokeWidth="3.4"
        strokeLinecap="round"
      />

      <path
        d="M18.2 48.8c8.8 3.1 19.3 3 28.2-.2"
        fill="none"
        stroke="currentColor"
        strokeWidth="3.4"
        strokeLinecap="round"
      />

      <path
        d="M49 14l1.8 4.4 4.4 1.8-4.4 1.8-1.8 4.4-1.8-4.4-4.4-1.8 4.4-1.8L49 14Z"
        fill="currentColor"
      />

      <path
        d="M13 18l1.2 2.9 2.9 1.2-2.9 1.2-1.2 2.9-1.2-2.9-2.9-1.2 2.9-1.2L13 18Z"
        fill="currentColor"
      />
    </svg>
  );
}


/* =========================================================
   Doctor Icon
   ========================================================= */

function DoctorHeartIcon() {
  return (
    <svg
      viewBox="0 0 64 64"
      aria-hidden="true"
      className="reward-svg"
    >
      <path
        d="M32 51.6 14.2 35.7C5.9 28.3 10.5 14.2 21.7 14.2c5.1 0 8.1 2.8 10.3 6.1 2.2-3.3 5.2-6.1 10.3-6.1 11.2 0 15.8 14.1 7.5 21.5L32 51.6Z"
        fill="none"
        stroke="currentColor"
        strokeWidth="3.5"
        strokeLinejoin="round"
      />

      <path
        d="M32 24v16M24 32h16"
        stroke="currentColor"
        strokeWidth="4"
        strokeLinecap="round"
      />

      <path
        d="M51 12l1.4 3.5 3.5 1.4-3.5 1.4L51 21.8l-1.4-3.5-3.5-1.4 3.5-1.4L51 12Z"
        fill="currentColor"
      />
    </svg>
  );
}


/* =========================================================
   Page
   ========================================================= */

export default function DailyCheckinPage() {

  const router =
    useRouter();


  const [
    userId,
    setUserId,
  ] =
    useState("");


  const [
    status,
    setStatus,
  ] =
    useState<CheckinStatus | null>(
      null
    );


  const [
    loaded,
    setLoaded,
  ] =
    useState(false);


  const [
    submitting,
    setSubmitting,
  ] =
    useState(false);


  const [
    syncUnavailable,
    setSyncUnavailable,
  ] =
    useState(false);


  const [
    toast,
    setToast,
  ] =
    useState<ToastState>({
      visible:
        false,

      message:
        "",
    });


  const toastTimerRef =
    useRef<
      ReturnType<typeof setTimeout>
      | null
    >(null);


  /* =======================================================
     Toast
     ======================================================= */

  function showToast(
    message: string
  ) {

    if (
      toastTimerRef.current
    ) {
      clearTimeout(
        toastTimerRef.current
      );
    }


    setToast({
      visible:
        true,

      message,
    });


    toastTimerRef.current =
      setTimeout(
        () => {

          setToast(
            (current) => ({
              ...current,

              visible:
                false,
            })
          );

        },
        2500
      );

  }


  /* =======================================================
     第一次進頁面：向後端取得簽到狀態
     ======================================================= */

  useEffect(() => {

    let cancelled =
      false;


    async function loadCheckin() {

      const uid =
        getOrCreateCheckinUserId();


      setUserId(
        uid
      );


      const cachedStatus =
        readLocal<CheckinStatus | null>(
          getCheckinCacheKey(uid),
          null
        );


      if (
        !cancelled &&
        isStatusForUser(cachedStatus, uid)
      ) {
        setStatus(
          cachedStatus
        );
      }


      try {

        const result =
          await getCheckinStatus(
            uid
          );


        if (
          !isStatusForUser(result, uid)
        ) {
          throw new Error(
            "簽到資料與目前登入帳號不一致"
          );
        }


        if (
          !cancelled
        ) {
          setStatus(
            result
          );

          writeLocal(
            getCheckinCacheKey(uid),
            result
          );

          setSyncUnavailable(
            false
          );
        }

      } catch (error) {

        console.error(
          "Failed to load daily check-in status:",
          error
        );


        if (
          !cancelled
        ) {

          setSyncUnavailable(
            true
          );


          showToast(
            isStatusForUser(cachedStatus, uid)
              ? "目前顯示上次同步的簽到紀錄，連線恢復後再更新。"
              : error instanceof Error
                ? error.message
                : "無法取得簽到資料"
          );

        }

      } finally {

        if (
          !cancelled
        ) {
          setLoaded(
            true
          );
        }

      }

    }


    loadCheckin();


    return () => {

      cancelled =
        true;

    };

  }, []);


  /* =======================================================
     清除 Toast Timer
     ======================================================= */

  useEffect(() => {

    return () => {

      if (
        toastTimerRef.current
      ) {

        clearTimeout(
          toastTimerRef.current
        );

      }

    };

  }, []);


  /* =======================================================
     Derived State
     ======================================================= */

  const currentCycle =
    status
      ?.current_cycle
      ?? 1;


  const completedCount =
    status
      ?.completed_count
      ?? 0;


  const currentCycleCheckins =
    status
      ?.current_cycle_checkins
      ?? [];


  const cycleCompleted =
    status
      ?.cycle_completed
      ?? false;


  const checkedInToday =
    status
      ?.today_checked_in
      ?? false;


  const beautyUnlocked =
    status
      ?.beauty_unlocked
      ?? false;


  const doctorUnlocked =
    status
      ?.doctor_unlocked
      ?? false;


  const beautyRemaining =
    status
      ?.beauty_remaining
      ?? BEAUTY_UNLOCK_DAY;


  const doctorRemaining =
    status
      ?.doctor_remaining
      ?? DOCTOR_UNLOCK_DAY;


  const points =
    status
      ?.points
      ?? 0;


  /* =======================================================
     Check-in
     ======================================================= */

  async function handleCheckin() {

    if (
      !loaded ||
      !status ||
      !userId ||
      submitting ||
      !status.can_check_in
    ) {
      return;
    }


    try {

      setSubmitting(
        true
      );


      const result =
        await submitDailyCheckin(
          userId
        );


      /*
       * 前端不自行 +10P，
       * 也不自行決定 Day 幾。
       *
       * 完全使用後端最新狀態。
       */
      if (
        !isStatusForUser(
          result.status,
          userId
        )
      ) {
        throw new Error(
          "簽到資料與目前登入帳號不一致"
        );
      }


      setStatus(
        result.status
      );


      writeLocal(
        getCheckinCacheKey(userId),
        result.status
      );


      setSyncUnavailable(
        false
      );


      showToast(
        result.message
      );

    } catch (error) {

      console.error(
        "Daily check-in failed:",
        error
      );


      showToast(
        error instanceof Error
          ? error.message
          : "簽到失敗，請稍後再試"
      );

    } finally {

      setSubmitting(
        false
      );

    }

  }


  /* =======================================================
     Doctor Consultation
     ======================================================= */

  function startSkinConsult() {

    if (
      !doctorUnlocked
    ) {
      return;
    }


    router.push(
      "/chat?flow=skin_consult"
    );

  }


  /* =======================================================
     Button Text
     ======================================================= */

  const checkinButtonText =
    !loaded
      ? "載入中..."
      : submitting
        ? "簽到中..."
        : syncUnavailable
          ? "同步暫時中斷"
          : cycleCompleted
          ? "本輪 14 天已完成"
          : checkedInToday
            ? "今日已簽到"
            : "今日簽到";


  /* =======================================================
     Render
     ======================================================= */

  return (
    <div className="content-wrap daily-page">

      <PageHeader
        eyebrow="DAILY BEAUTY"
        title="每日簽到集點卡"
        description="每天簽到領點數，連續簽到解鎖更多獎勵及功能 ✦"
      />


      {/* ===================================================
          14-Day Check-in
          =================================================== */}

      <section className="retro-frame checkin-card">

        {/* 我的點數固定最右邊 */}
        <div
          className="checkin-card-topline"
          style={{
            width: "100%",
            display: "flex",
            justifyContent: "flex-end",
            alignItems: "center",
          }}
        >

          <div className="points-ticket">

            <span>
              我的點數
            </span>


            <strong>
              {points}P
            </strong>

          </div>

        </div>


        {/* ===============================================
            14 天星星
            =============================================== */}

        <div
          className="stamp-grid"
          aria-label={`第 ${currentCycle} 輪 14 天簽到進度`}
        >

          {Array.from(
            {
              length:
                TOTAL_DAYS,
            },
            (
              _,
              index
            ) => {

              const day =
                index + 1;


              const entry =
                currentCycleCheckins.find(
                  (item) =>
                    item.day_number ===
                    day
                );


              const done =
                Boolean(
                  entry
                );


              return (
                <div
                  key={day}
                  className={`stamp-item ${
                    done
                      ? "done"
                      : ""
                  }`}
                >

                  <span>
                    第{day}天
                  </span>


                  <b
                    aria-label={
                      done
                        ? `第 ${day} 天已簽到`
                        : `第 ${day} 天尚未簽到`
                    }
                    title={
                      entry
                        ?.date
                        ? `簽到日期：${entry.date}`
                        : undefined
                    }
                  >
                    {done
                      ? "★"
                      : "☆"}
                  </b>

                </div>
              );

            }
          )}

        </div>


        {/* ===============================================
            Check-in Button + Toast
            =============================================== */}

        <div className="checkin-action-area">

          <button
            type="button"
            className={`glossy-primary checkin-button ${
              !loaded || submitting
                ? "is-loading"
                : ""
            }`}
            aria-busy={
              !loaded || submitting
            }
            onClick={
              handleCheckin
            }
            disabled={
              !loaded ||
              !status ||
              submitting ||
              syncUnavailable ||
              cycleCompleted ||
              checkedInToday
            }
          >
            {checkinButtonText}
          </button>


          <div
            className={`checkin-toast ${
              toast.visible
                ? "is-visible"
                : ""
            }`}
            role="status"
            aria-live="polite"
          >
            {toast.message}
          </div>

        </div>


        {/* ===============================================
            Day 14 Complete
            =============================================== */}

        {cycleCompleted ? (

          <p className="next-cycle-note">

            ♡ 本輪完成紀錄會保留至今天結束，
            明天進入頁面時會自動開始第{" "}
            {currentCycle + 1} 輪。

          </p>

        ) : null}

      </section>


      {/* ===================================================
          每日美妝小知識
          Day 5 後永久解鎖
          =================================================== */}

      <section
        className={`magazine-card lavender-card unlockable-card ${
          beautyUnlocked
            ? "is-unlocked"
            : "is-locked"
        }`}
      >

        <div className="unlockable-content">

          <div
            className="magazine-icon beauty-reward-icon"
            aria-hidden="true"
          >
            <BeautyCompactIcon />
          </div>


          <div>

            <span>
              每日美妝小知識
            </span>


            <h2>
              保養不是步驟越多越好，而是越適合自己越好。
            </h2>


            <p>
              從清潔、保濕與防曬開始，
              建立能長期維持的基礎習慣。
            </p>

          </div>

        </div>


        {!beautyUnlocked ? (

          <div className="locked-overlay">

            {/* 鎖頭＋文字整組置中 */}
            <div
              className="locked-center"
              style={{
                width: "100%",
                height: "100%",
                display: "flex",
                justifyContent: "center",
                alignItems: "center",
              }}
            >

              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: "28px",
                }}
              >

                {/* 鎖頭圓框 */}
                <div
                  className="lock-badge"
                  aria-hidden="true"
                  style={{
                    position: "relative",
                    flexShrink: 0,
                    margin: 0,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >

                  {/* 鎖頭上半部 */}
                  <span
                    className="lock-shackle"
                    style={{
                      left: "50%",
                      transform:
                        "translateX(-50%)",
                    }}
                  />


                  {/* 鎖頭下半部 */}
                  <span
                    className="lock-body"
                    style={{
                      left: "50%",
                      transform:
                        "translateX(-50%)",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                    }}
                  >
                    ●
                  </span>

                </div>


                {/* 解鎖文字 */}
                <div
                  className="unlock-copy"
                  style={{
                    textAlign: "left",
                    flexShrink: 0,
                  }}
                >

                  <strong>
                    簽到滿 {BEAUTY_UNLOCK_DAY} 天解鎖
                  </strong>


                  <span>
                    還差 {beautyRemaining} 天，
                    就能查看每日美妝小知識！
                  </span>

                </div>

              </div>

            </div>

          </div>

        ) : (

          <div className="unlocked-ribbon">
            已解鎖 ♡
          </div>

        )}

      </section>


      {/* ===================================================
          皮膚科醫師建議
          Day 7 後永久解鎖
          =================================================== */}

      <section
        className={`magazine-card coffee-card unlockable-card ${
          doctorUnlocked
            ? "is-unlocked"
            : "is-locked"
        }`}
      >

        <div className="unlockable-content doctor-card-content">

          <div
            className="doctor-reward-icon"
            aria-hidden="true"
          >
            <DoctorHeartIcon />
          </div>


          <div>

            <span>
              皮膚科醫師建議
            </span>


            <h2>
              最近有肌膚問題嗎？先記錄症狀與持續時間。
            </h2>


            <p>
              點擊後可進入膚況諮詢，
              整理部位、程度與目前使用產品。
            </p>

          </div>

        </div>


        {!doctorUnlocked ? (

          <div className="locked-overlay">

            {/* 鎖頭＋文字整組置中 */}
            <div
              className="locked-center"
              style={{
                width: "100%",
                height: "100%",
                display: "flex",
                justifyContent: "center",
                alignItems: "center",
              }}
            >

              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: "28px",
                }}
              >

                {/* 鎖頭圓框 */}
                <div
                  className="lock-badge mint-lock"
                  aria-hidden="true"
                  style={{
                    position: "relative",
                    flexShrink: 0,
                    margin: 0,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >

                  {/* 鎖頭上半部 */}
                  <span
                    className="lock-shackle"
                    style={{
                      left: "50%",
                      transform:
                        "translateX(-50%)",
                    }}
                  />


                  {/* 鎖頭下半部 */}
                  <span
                    className="lock-body"
                    style={{
                      left: "50%",
                      transform:
                        "translateX(-50%)",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                    }}
                  >
                    ●
                  </span>

                </div>


                {/* 解鎖文字 */}
                <div
                  className="unlock-copy"
                  style={{
                    textAlign: "left",
                    flexShrink: 0,
                  }}
                >

                  <strong>
                    簽到滿 {DOCTOR_UNLOCK_DAY} 天解鎖
                  </strong>


                  <span>
                    還差 {doctorRemaining} 天，
                    就能解鎖皮膚科建議！
                  </span>

                </div>

              </div>

            </div>

          </div>

        ) : (

          <div className="unlocked-ribbon mint-ribbon">
            已解鎖 ♡
          </div>

        )}

      </section>

    </div>
  );
}