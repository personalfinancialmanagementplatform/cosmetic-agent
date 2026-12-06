import type { CheckinStatus } from "./checkin-api";

const DAY_MS = 86_400_000;
const TAIPEI_OFFSET_MS = 8 * 60 * 60 * 1000;
export const taipeiCheckinDay = (now = Date.now()) =>
  new Date(now + TAIPEI_OFFSET_MS).toISOString().slice(0, 10);
export const nextCheckinDayDelay = (now = Date.now()) =>
  DAY_MS - ((now + TAIPEI_OFFSET_MS) % DAY_MS) + 50;

export type CheckinSyncState = {
  userId: string;
  status: CheckinStatus | null;
  loaded: boolean;
  refreshing: boolean;
  submitting: boolean;
  syncUnavailable: boolean;
  error: string;
};
export const initialCheckinSyncState: CheckinSyncState = {
  userId: "", status: null, loaded: false, refreshing: false,
  submitting: false, syncUnavailable: true, error: "",
};

type Options = {
  identity(): Promise<{ userId: string } | null>;
  load(userId: string): Promise<CheckinStatus>;
  cached(userId: string): CheckinStatus | null;
  save(userId: string, status: CheckinStatus): void;
  changed(state: CheckinSyncState): void;
  unauthenticated(): void;
  online(): boolean;
  visible(): boolean;
  now?: () => number;
  setTimer?: typeof setTimeout;
  clearTimer?: typeof clearTimeout;
};

/** Coordinate reads only. Never submits or retries a check-in. */
export function createCheckinSync(options: Options) {
  const now = options.now ?? Date.now;
  const setTimer = options.setTimer ?? setTimeout;
  const clearTimer = options.clearTimer ?? clearTimeout;
  let state = { ...initialCheckinSyncState };
  let stopped = false;
  let revision = 0;
  let pending: Promise<void> | null = null;
  let refreshAfterMutation = false;
  let queuedRefresh = false;
  let pendingRevision = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const publish = (patch: Partial<CheckinSyncState>) => {
    if (!stopped) { state = { ...state, ...patch }; options.changed(state); }
  };
  const clearDeadline = () => { if (timer !== undefined) clearTimer(timer); timer = undefined; };
  function scheduleDayChange() {
    clearDeadline();
    if (stopped || !options.visible() || !options.online()) return;
    timer = setTimer(() => {
      timer = undefined;
      publish({ syncUnavailable: true });
      void refresh();
    }, nextCheckinDayDelay(now()));
  }
  function offline() {
    revision++;
    clearDeadline();
    publish({ loaded: true, syncUnavailable: true, error: "目前已離線，顯示上次同步紀錄；恢復連線後會重新確認。" });
  }
  function refresh(): Promise<void> {
    if (stopped || !options.visible()) return Promise.resolve();
    if (!options.online()) { offline(); return Promise.resolve(); }
    if (state.submitting) { refreshAfterMutation = true; return Promise.resolve(); }
    if (pending) { return pending; }
    clearDeadline();
    const token = revision;
    pendingRevision = token;
    const startedDay = taipeiCheckinDay(now());
    const current = () => !stopped && token === revision && options.online();
    publish({ refreshing: true, syncUnavailable: true, error: "" });
    const request = (async () => {
      try {
        const identity = await options.identity();
        if (!current()) return;
        if (!identity) {
          publish({ userId: "", status: null, loaded: false });
          options.unauthenticated();
          return;
        }
        const uid = identity.userId;
        if (uid !== state.userId) {
          const cached = options.cached(uid);
          publish({ userId: uid, status: cached?.user_id === uid ? cached : null });
        }
        const result = await options.load(uid);
        if (!current()) return;
        if (!result.ok || result.user_id !== uid) throw new Error("簽到資料與目前登入帳號不一致，請重新確認。");
        if (result.today !== taipeiCheckinDay(now())) {
          // A read straddling midnight gets one new-day read, never a retry loop.
          if (startedDay !== taipeiCheckinDay(now())) queuedRefresh = true;
          throw new Error("checkin_day_changed");
        }
        options.save(uid, result);
        publish({ status: result, loaded: true, syncUnavailable: false });
      } catch {
        if (current()) publish({ loaded: true, syncUnavailable: true, error: "暫時無法同步簽到資料。請確認連線後按「重新整理狀態」；系統不會自動替你簽到。" });
      } finally {
        if (!stopped) {
          publish({ refreshing: false });
          scheduleDayChange();
        }
      }
    })().finally(() => {
      if (pending === request) pending = null;
      if (queuedRefresh && !stopped) {
        queuedRefresh = false;
        void refresh();
      }
    });
    pending = request;
    return request;
  }
  function resume() {
    if (stopped || !options.visible()) return;
    // An offline event invalidates a pending response. Wait for that bounded
    // request to finish before starting the reconnect read.
    if (pending && pendingRevision !== revision && options.online()) queuedRefresh = true;
    void refresh();
  }
  function beginCheckin(): string | null {
    if (stopped || pending || state.refreshing || state.submitting || state.syncUnavailable || !options.online() || !state.status?.can_check_in) return null;
    if (state.status.today !== taipeiCheckinDay(now())) {
      publish({ syncUnavailable: true });
      void refresh();
      return null;
    }
    publish({ submitting: true });
    return state.userId;
  }
  function completeCheckin(result: CheckinStatus) {
    if (stopped) return;
    if (!result.ok || result.user_id !== state.userId) throw new Error("簽到資料與目前登入帳號不一致");
    options.save(state.userId, result);
    const stale = result.today !== taipeiCheckinDay(now()) || !options.online();
    publish({ status: result, submitting: false, syncUnavailable: stale, error: "" });
    const refreshNeeded = refreshAfterMutation || stale;
    refreshAfterMutation = false;
    if (refreshNeeded) void refresh(); else scheduleDayChange();
  }
  function failCheckin() {
    refreshAfterMutation = false;
    publish({ submitting: false, syncUnavailable: true, error: "這次簽到結果尚未確認，請先重新整理狀態；不會自動重送簽到。" });
  }
  return {
    refresh, resume, offline, beginCheckin, completeCheckin, failCheckin,
    pause: clearDeadline,
    dispose() { stopped = true; revision++; clearDeadline(); },
  };
}
