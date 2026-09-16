"use client";

import Link from "next/link";

import {
  usePathname,
  useRouter,
} from "next/navigation";

import type {
  MouseEvent as ReactMouseEvent,
  ReactNode,
} from "react";

import {
  useEffect,
  useState,
} from "react";

import {
  Icon,
  type IconName,
} from "./Icon";

import {
  createConversation,
  deleteConversation,
  getChatHistory,
  listConversations,
  type ConversationSummary,
} from "@/lib/api";

import {
  readLocal,
} from "@/lib/storage";

/* =========================================================
Navigation Types
========================================================= */

type NavItem = {
  href: string;
  label: string;
  icon: IconName;
  external?: boolean;
};

type ConversationContextMenu = {
  conversationId: string;
  conversationTitle: string;
  x: number;
  y: number;
};

/* =========================================================
Navigation
========================================================= */

const navItems: NavItem[] = [
  { href: "/", label: "首頁", icon: "home" },
  {
    href:
      "/daily-checkin",

    label:
      "每日簽到",

    icon:
      "calendar",
  },

  {
    href:
      "/skin-report",

    label:
      "膚況分析報告",

    icon:
      "chart",
  },

  {
    href:
      "https://www.tomods.com.tw/",

    label:
      "三友專區",

    icon:
      "store",

    external:
      true,
  },
];

const sidebarIconPaths:
  Partial<Record<IconName, string>> = {
  home: "/blink-home-icon-v3.png",
  user:
    "/sidebar-icons/profile-v3.png",
  calendar:
    "/sidebar-icons/calendar-v2.png",
  chart:
    "/sidebar-icons/skin-report-v2.png",
  store:
    "/sidebar-icons/store-v3.png",
  chat:
    "/sidebar-icons/chat-v3.png",
};

function SidebarImageIcon({
  name,
}: {
  name: IconName;
}) {
  const src = sidebarIconPaths[name];

  if (!src) {
    return <Icon name={name} />;
  }

  return (
    <img
      src={src}
      alt=""
      aria-hidden="true"
      className="sidebar-image-icon"
    />
  );
}

/* =========================================================
Login Storage Keys
========================================================= */

const USER_ID_KEY =
  "blink_user_id";

const DISPLAY_NAME_KEY =
  "blink_display_name";

const AUTH_PROVIDER_KEY =
  "blink_auth_provider";

const EMAIL_KEY =
  "blink_email";

/* =========================================================
Auth Identity
========================================================= */

type AuthIdentity = {
  userId: string;
  displayName: string;
  provider: string;
};

function getStoredAuthIdentity():
  AuthIdentity {
  const storedUserId =
    readLocal<string>(
      USER_ID_KEY,
      "",
    );

  const storedDisplayName =
    readLocal<string>(
      DISPLAY_NAME_KEY,
      "",
    );

  const storedProvider =
    readLocal<string>(
      AUTH_PROVIDER_KEY,
      "",
    );

  return {
    userId:
      typeof storedUserId ===
        "string"
        ? storedUserId.trim()
        : "",

    displayName:
      typeof storedDisplayName ===
        "string"
        ? storedDisplayName.trim()
        : "",

    provider:
      typeof storedProvider ===
        "string"
        ? storedProvider.trim()
        : "",
  };
}

/* =========================================================
Provider Display
========================================================= */

function getProviderLabel(
  provider: string,
): string {
  switch (
    provider
  ) {
    case "line":
      return "LINE 登入";

    case "google":
      return "Google 登入";

    case "email":
      return "BLINK 帳號";

    default:
      return "已登入";
  }
}

/* =========================================================
Conversation Title
========================================================= */

function getConversationTitle(
  conversation:
    ConversationSummary,
): string {
  const title =
    (
      conversation.title ||
      ""
    ).trim();

  /*
   * 舊資料可能把後端
   * 內部控制指令當成標題。
   */
  if (
    !title ||
    /^(cycle_|confirm_|skip$)/i
      .test(
        title,
      )
  ) {
    return "新對話";
  }

  return title;
}

function summarizeConversationTitle(content: string): string {
  const normalized = content.replace(/s+/g, " " ).trim();
  if (!normalized) return "新對話";
  return normalized.length > 18 ? normalized.slice(0, 18) + "…" : normalized;
}

/* =========================================================
App Shell
========================================================= */

export function AppShell({
  children,
}: {
  children: ReactNode;
}) {
  const pathname =
    usePathname();

  const router =
    useRouter();

  /* =======================================================
  Login State
  ======================================================= */

  const [
    isLoggedIn,
    setIsLoggedIn,
  ] =
    useState(
      false,
    );

  const [
    displayName,
    setDisplayName,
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
  Conversation State
  ======================================================= */

  const [
    conversationOpen,
    setConversationOpen,
  ] =
    useState(
      false,
    );

  const [
    conversations,
    setConversations,
  ] =
    useState<
      ConversationSummary[]
    >(
      [],
    );

  const [
    conversationLoading,
    setConversationLoading,
  ] =
    useState(
      false,
    );

  const [
    activeConversationId,
    setActiveConversationId,
  ] =
    useState(
      "default",
    );

  const [
    conversationContextMenu,
    setConversationContextMenu,
  ] =
    useState<
      ConversationContextMenu
      | null
    >(
      null,
    );

  const [
    deletingConversationId,
    setDeletingConversationId,
  ] =
    useState(
      "",
    );

  const [
    mobileSidebarOpen,
    setMobileSidebarOpen,
  ] =
    useState(
      false,
    );

  const [
    accountMenuOpen,
    setAccountMenuOpen,
  ] =
    useState(
      false,
    );

  /* =======================================================
  Refresh Login State
  ======================================================= */

  function refreshAuthState() {
    const identity =
      getStoredAuthIdentity();

    setIsLoggedIn(
      Boolean(
        identity.userId,
      ),
    );

    setDisplayName(
      identity.displayName,
    );

    setAuthProvider(
      identity.provider,
    );
  }

  /* =======================================================
  Pathname Change

   /login
   ↓
   LINE / Google Login
   ↓
   /login/...-success
   ↓
   /
   ↓
   重新讀登入身份

  ======================================================= */

  useEffect(() => {
    refreshAuthState();

    /*
     * 換頁後自動收起手機版側邊欄，
     * 避免新頁面仍被選單與遮罩蓋住。
     */
    setMobileSidebarOpen(
      false,
    );

    setAccountMenuOpen(
      false,
    );

    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    pathname,
  ]);

  /* =======================================================
  Mobile Sidebar
  ======================================================= */

  useEffect(() => {
    if (
      !mobileSidebarOpen
    ) {
      return;
    }

    const previousOverflow =
      document.body.style
        .overflow;

    document.body.style
      .overflow = "hidden";

    function handleKeyDown(
      event: KeyboardEvent,
    ) {
      if (
        event.key ===
        "Escape"
      ) {
        setMobileSidebarOpen(
          false,
        );
      }
    }

    function handleResize() {
      if (
        window.innerWidth >
        790
      ) {
        setMobileSidebarOpen(
          false,
        );
      }
    }

    window.addEventListener(
      "keydown",
      handleKeyDown,
    );

    window.addEventListener(
      "resize",
      handleResize,
    );

    return () => {
      document.body.style
        .overflow =
        previousOverflow;

      window.removeEventListener(
        "keydown",
        handleKeyDown,
      );

      window.removeEventListener(
        "resize",
        handleResize,
      );
    };
  }, [
    mobileSidebarOpen,
  ]);

  /* =======================================================
  Auth Updated Event

   line-success/page.tsx
   google-success/page.tsx
   Profile save

   都可以 dispatch：

   blink-auth-updated

  ======================================================= */

  useEffect(() => {
    function handleAuthUpdated() {
      refreshAuthState();
    }

    /*
     * 同一個頁面內更新。
     */
    window.addEventListener(
      "blink-auth-updated",
      handleAuthUpdated,
    );

    /*
     * 不同 Browser Tab
     * 修改 localStorage 時更新。
     */
    window.addEventListener(
      "storage",
      handleAuthUpdated,
    );

    return () => {
      window.removeEventListener(
        "blink-auth-updated",
        handleAuthUpdated,
      );

      window.removeEventListener(
        "storage",
        handleAuthUpdated,
      );
    };

    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* =======================================================
  Logout
  ======================================================= */

  function handleLogout() {
    if (
      typeof window !==
      "undefined"
    ) {
      /*
       * 只清除「正式登入身份」。
       *
       * 不刪：
       *
       * blink_guest_user_id
       * blink-checkin-user-id
       *
       * 所以登出後仍可回到 Guest 模式。
       */

      window.localStorage
        .removeItem(
          USER_ID_KEY,
        );

      window.localStorage
        .removeItem(
          DISPLAY_NAME_KEY,
        );

      window.localStorage
        .removeItem(
          AUTH_PROVIDER_KEY,
        );

      /*
       * Google Login 保存的 Email。
       *
       * 登出一起清除，
       * 避免下一個帳號看到前一位的 Email。
       */
      window.localStorage
        .removeItem(
          EMAIL_KEY,
        );
    }

    setIsLoggedIn(
      false,
    );

    setDisplayName(
      "",
    );

    setAuthProvider(
      "",
    );

    setConversationOpen(
      false,
    );

    setConversations(
      [],
    );

    setConversationContextMenu(
      null,
    );

    setMobileSidebarOpen(
      false,
    );

    /*
     * 登出後留在 BLINK AI 首頁。
     */
    router.push(
      "/",
    );
  }

  /* =======================================================
  Current User ID
  ======================================================= */

  function getCurrentUserId():
    string {
    const identity =
      getStoredAuthIdentity();

    return (
      identity.userId
    );
  }

  /* =======================================================
  Conversation Sidebar
  ======================================================= */

  async function loadConversations() {
    const userId =
      getCurrentUserId();

    if (
      !userId
    ) {
      setConversations(
        [],
      );

      return;
    }

    setConversationLoading(
      true,
    );

    try {
      const result =
        await listConversations(
          userId,
        );

      const hydrated = await Promise.all(
        result.map(async (conversation) => {
          if (getConversationTitle(conversation) !== "新對話") return conversation;
          try {
            const history = await getChatHistory(userId, conversation.conversation_id);
            const firstUserMessage = history.find(
              (message) => message.role === "user" && message.content.trim(),
            );
            return firstUserMessage
              ? { ...conversation, title: summarizeConversationTitle(firstUserMessage.content) }
              : conversation;
          } catch {
            return conversation;
          }
        }),
      );
      setConversations(hydrated);
    } catch (
      error
    ) {
      console.error(
        "Load conversations failed:",
        error,
      );

      setConversations(
        [],
      );
    } finally {
      setConversationLoading(
        false,
      );
    }
  }

  async function toggleConversationPanel() {
    const nextOpen =
      !conversationOpen;

    setConversationOpen(
      nextOpen,
    );

    if (
      nextOpen
    ) {
      const userId =
        getCurrentUserId();

      if (
        !userId
      ) {
        setConversationOpen(
          false,
        );

        router.push(
          "/login",
        );

        return;
      }

      await loadConversations();
    }
  }

  function openConversation(
    conversationId: string,
  ) {
    const normalized =
      (
        conversationId ||
        "default"
      ).trim() ||
      "default";

    setActiveConversationId(
      normalized,
    );

    setMobileSidebarOpen(
      false,
    );

    router.push(
      "/chat?conversation_id=" +
        encodeURIComponent(
          normalized,
        ),
    );
  }

  function openConversationMenu(
    event:
      ReactMouseEvent<
        HTMLButtonElement
      >,
    conversation:
      ConversationSummary,
  ) {
    event.preventDefault();
    event.stopPropagation();

    const menuWidth =
      190;

    const menuHeight =
      58;

    const triggerRect =
      event.currentTarget
        .getBoundingClientRect();

    const x =
      Math.max(
        8,
        Math.min(
          triggerRect.right
            - menuWidth,
          window.innerWidth
            - menuWidth
            - 8,
        ),
      );

    const y =
      Math.max(
        8,
        Math.min(
          triggerRect.bottom + 6,
          window.innerHeight
            - menuHeight
            - 8,
        ),
      );

    setConversationContextMenu({
      conversationId:
        conversation
          .conversation_id,

      conversationTitle:
        getConversationTitle(
          conversation,
        ),

      x,
      y,
    });
  }

  async function handleDeleteConversation() {
    const selected =
      conversationContextMenu;

    if (!selected) {
      return;
    }

    const userId =
      getCurrentUserId();

    if (!userId) {
      setConversationContextMenu(
        null,
      );

      router.push(
        "/login",
      );

      return;
    }

    const confirmed =
      window.confirm(
        `確定要刪除「${
          selected.conversationTitle
        }」嗎？\n\n刪除後無法復原。`,
      );

    if (!confirmed) {
      setConversationContextMenu(
        null,
      );

      return;
    }

    setDeletingConversationId(
      selected.conversationId,
    );

    try {
      await deleteConversation(
        userId,
        selected.conversationId,
      );

      const remainingConversations =
        conversations.filter(
          conversation =>
            conversation
              .conversation_id
            !== selected
              .conversationId,
        );

      setConversations(
        remainingConversations,
      );

      setConversationContextMenu(
        null,
      );

      if (
        activeConversationId
        === selected.conversationId
      ) {
        if (
          remainingConversations
            .length > 0
        ) {
          openConversation(
            remainingConversations[0]
              .conversation_id,
          );

        } else {
          try {
            const newConversation =
              await createConversation(
                userId,
              );

            setConversations([
              newConversation,
            ]);

            openConversation(
              newConversation
                .conversation_id,
            );

          } catch (
            createError
          ) {
            console.error(
              "Create conversation after delete failed:",
              createError,
            );

            setActiveConversationId(
              "default",
            );

            router.push(
              "/chat",
            );
          }
        }
      }

      window.dispatchEvent(
        new Event(
          "blink-conversations-updated",
        ),
      );

    } catch (
      error
    ) {
      console.error(
        "Delete conversation failed:",
        error,
      );

      window.alert(
        "刪除對話失敗，請稍後再試。",
      );

    } finally {
      setDeletingConversationId(
        "",
      );
    }
  }

  useEffect(() => {
    function closeConversationMenu() {
      setConversationContextMenu(
        null,
      );
    }

    function handleMenuKeyDown(
      event: KeyboardEvent,
    ) {
      if (
        event.key ===
        "Escape"
      ) {
        closeConversationMenu();
      }
    }

    window.addEventListener(
      "click",
      closeConversationMenu,
    );

    window.addEventListener(
      "resize",
      closeConversationMenu,
    );

    window.addEventListener(
      "scroll",
      closeConversationMenu,
      true,
    );

    window.addEventListener(
      "keydown",
      handleMenuKeyDown,
    );

    return () => {
      window.removeEventListener(
        "click",
        closeConversationMenu,
      );

      window.removeEventListener(
        "resize",
        closeConversationMenu,
      );

      window.removeEventListener(
        "scroll",
        closeConversationMenu,
        true,
      );

      window.removeEventListener(
        "keydown",
        handleMenuKeyDown,
      );
    };
  }, []);

  /* =======================================================
  URL → Active Conversation
  ======================================================= */

  useEffect(() => {
    if (
      typeof window ===
      "undefined"
    ) {
      return;
    }

    const params =
      new URLSearchParams(
        window.location.search,
      );

    setActiveConversationId(
      params.get(
        "conversation_id",
      ) ||
        "default",
    );
  }, [
    pathname,
  ]);

  /* =======================================================
  Conversation Updated Event

   ChatPage 建立新對話
   或更新標題後通知 AppShell。

  ======================================================= */

  useEffect(() => {
    function handleUpdated() {
      if (
        conversationOpen
      ) {
        void loadConversations();
      }
    }

    window.addEventListener(
      "blink-conversations-updated",
      handleUpdated,
    );

    return () => {
      window.removeEventListener(
        "blink-conversations-updated",
        handleUpdated,
      );
    };

    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    conversationOpen,
  ]);

  /* =======================================================
  Chat Page
  ======================================================= */

  const isChatPage =
    pathname ===
    "/chat";

  /* =======================================================
  Login Pages
  ======================================================= */

  const isLoginPage =
    pathname.startsWith(
      "/login",
    );

  if (
    isLoginPage
  ) {
    return (
      <>
        {children}
      </>
    );
  }

  /* =======================================================
  Sidebar Account Name
  ======================================================= */

  const accountName =
    displayName ||
    "我的 BLINK";

  const providerLabel =
    getProviderLabel(
      authProvider,
    );

  /* =======================================================
  Render
  ======================================================= */

  return (
    <div className="app-shell">

      {/* ===================================================
          Mobile Top Bar
      =================================================== */}

      <header className="mobile-app-bar">

        <button
          type="button"
          className="mobile-menu-button"
          aria-label="開啟選單"
          aria-controls="primary-sidebar"
          aria-expanded={
            mobileSidebarOpen
          }
          onClick={() => {
            setConversationContextMenu(
              null,
            );

            setMobileSidebarOpen(
              true,
            );
          }}
        >
          <span aria-hidden="true" />
          <span aria-hidden="true" />
          <span aria-hidden="true" />
        </button>

        <Link
          href="/"
          className="mobile-app-brand"
          aria-label="回到 BLINK AI 首頁"
          onClick={() =>
            setMobileSidebarOpen(
              false,
            )
          }
        >
          <strong>
            BLINK AI
          </strong>

          <small>
            MY BEAUTY COMPANION
          </small>
        </Link>

        <span
          className="mobile-app-bar-balance"
          aria-hidden="true"
        />

      </header>

      <button
        type="button"
        className={`mobile-sidebar-backdrop ${
          mobileSidebarOpen
            ? "is-visible"
            : ""
        }`}
        aria-label="關閉選單"
        tabIndex={
          mobileSidebarOpen
            ? 0
            : -1
        }
        onClick={() =>
          setMobileSidebarOpen(
            false,
          )
        }
      />

      {/* ===================================================
          Sidebar
      =================================================== */}

      <aside
        id="primary-sidebar"
        className={`sidebar ${
          mobileSidebarOpen
            ? "is-mobile-open"
            : ""
        }`}
      >

        <div className="mobile-sidebar-heading">
          <button
            type="button"
            className="mobile-sidebar-close"
            aria-label="關閉選單"
            onClick={() =>
              setMobileSidebarOpen(
                false,
              )
            }
          >
            <span aria-hidden="true" />
          </button>
        </div>

        <div
          className="sidebar-window-dots"
          aria-hidden="true"
        >
          <i />
        </div>

        <Link
          href="/"
          className="brand"
          aria-label="回到 BLINK AI 首頁"
          onClick={() =>
            setMobileSidebarOpen(
              false,
            )
          }
        >

          <span className="brand-main">
            BLINK AI
          </span>

          <span className="brand-sub">
            MY BEAUTY COMPANION
          </span>

        </Link>

        <nav
          className="nav-list"
          aria-label="主要導覽"
        >

          {navItems.map(
            (
              item,
            ) => {

              if (
                item.external
              ) {
                return (
                  <a
                    key={
                      item.href
                    }
                    href={
                      item.href
                    }
                    target="_blank"
                    rel="noopener noreferrer"
                    className="nav-item"
                    onClick={() =>
                      setMobileSidebarOpen(
                        false,
                      )
                    }
                  >

                    <span className="nav-icon">
                      <SidebarImageIcon
                        name={item.icon}
                      />
                    </span>

                    <span>
                      {item.label}
                    </span>

                    <span
                      className="nav-arrow"
                      aria-hidden="true"
                    >
                      ›
                    </span>

                  </a>
                );
              }

              const active =
                pathname ===
                  item.href ||
                (
                  item.href ===
                    "/profile" &&
                  pathname ===
                    "/personality-quiz"
                );

              return (
                <Link
                  key={
                    item.href
                  }
                  href={
                    item.href
                  }
                  className={`nav-item ${
                    active
                      ? "is-active"
                      : ""
                  }`}
                  onClick={() =>
                    setMobileSidebarOpen(
                      false,
                    )
                  }
                >

                  <span className="nav-icon">
                    <SidebarImageIcon
                        name={item.icon}
                      />
                  </span>

                  <span>
                    {item.label}
                  </span>

                  <span
                    className="nav-arrow"
                    aria-hidden="true"
                  >
                    ›
                  </span>

                </Link>
              );
            },
          )}

        </nav>

        {/* =================================================
        對話紀錄
        ================================================= */}
        
        <div className="sidebar-chat-section">
        
          <button
            type="button"
            className={`nav-item sidebar-chat-toggle ${
              isChatPage
                ? "is-active"
                : ""
            }`}
            aria-expanded={
              conversationOpen
            }
            aria-controls="conversation-sidebar"
            onClick={() =>
              void toggleConversationPanel()
            }
          >
        
            <span className="nav-icon sidebar-chat-toggle-icon">
              <SidebarImageIcon
                name="chat"
              />
            </span>
        
            <span className="sidebar-chat-toggle-label">
              對話紀錄
            </span>
        
            <span
              className={`nav-arrow sidebar-chat-toggle-arrow ${
                conversationOpen
                  ? "is-open"
                  : ""
              }`}
              aria-hidden="true"
            >
              ›
            </span>
        
          </button>
        
          {conversationOpen && (
        
            <div
              id="conversation-sidebar"
              className="conversation-inline-panel"
            >
        
              <div
                className="conversation-list"
                aria-live="polite"
              >
        
                {conversationLoading &&
                conversations.length ===
                  0 ? (
        
                  <p className="conversation-empty">
                    載入中…
                  </p>
        
                ) : conversations.length ===
                  0 ? (
        
                  <p className="conversation-empty">
                    尚無對話紀錄
                  </p>
        
                ) : (
        
                  conversations.map(
                    (
                      conversation,
                    ) => {
        
                      const active =
                        conversation
                          .conversation_id ===
                        activeConversationId;
        
                      const conversationTitle =
                        getConversationTitle(
                          conversation,
                        );
        
                      const isNewChat =
                        conversationTitle ===
                        "新對話";
        
                      return (
        
                        <div
                          key={
                            conversation
                              .conversation_id
                          }
                          className={`conversation-item ${
                            active
                              ? "is-active"
                              : ""
                          } ${
                            isNewChat
                              ? "is-new-chat"
                              : ""
                          }`}
                          title={
                            conversationTitle
                          }
                        >

                          <button
                            type="button"
                            className="conversation-item-open"
                            onClick={() =>
                              openConversation(
                                conversation
                                  .conversation_id,
                              )
                            }
                          >
                            <span className="conversation-item-title">
                              {conversationTitle}
                            </span>
                          </button>

                          <button
                            type="button"
                            className="conversation-item-more"
                            aria-label={`開啟「${conversationTitle}」的操作選單`}
                            aria-haspopup="menu"
                            aria-expanded={
                              conversationContextMenu
                                ?.conversationId ===
                              conversation
                                .conversation_id
                            }
                            onClick={event =>
                              openConversationMenu(
                                event,
                                conversation,
                              )
                            }
                          >
                            <span
                              className="conversation-more-dots"
                              aria-hidden="true"
                            >
                              <i />
                              <i />
                              <i />
                            </span>
                          </button>

                        </div>
        
                      );
                    },
                  )
        
                )}
        
              </div>
        
            </div>
        
          )}

          {conversationContextMenu && (

            <div
              className="conversation-context-menu"
              role="menu"
              aria-label="對話操作"
              style={{
                left:
                  conversationContextMenu.x,

                top:
                  conversationContextMenu.y,
              }}
              onClick={event =>
                event.stopPropagation()
              }
              onContextMenu={event =>
                event.preventDefault()
              }
            >

              <button
                type="button"
                role="menuitem"
                className="conversation-context-delete"
                disabled={
                  deletingConversationId
                  === conversationContextMenu
                    .conversationId
                }
                onClick={() =>
                  void handleDeleteConversation()
                }
              >

                <svg
                  className="conversation-context-delete-icon"
                  viewBox="0 0 24 24"
                  aria-hidden="true"
                >
                  <path d="M4 7h16M9 7V4h6v3m-9 0 1 13h10l1-13M10 11v5m4-5v5" />
                </svg>

                <span>
                  {deletingConversationId
                    === conversationContextMenu
                      .conversationId
                    ? "刪除中…"
                    : "刪除對話"}
                </span>

              </button>

            </div>

          )}
        
        </div>

        {/* =================================================
            Account / Login Footer
        ================================================= */}

        <div className="sidebar-footer">

          {isLoggedIn ? (

            <div
              className="
                sidebar-account-card
                sidebar-account-card--logged-in
              "
            >

              <span className="sidebar-account-copy">

                <strong>
                  {accountName}
                </strong>

                <small>
                  已登入
                </small>

              </span>

              <button
                type="button"
                className="sidebar-account-menu-button"
                aria-label="開啟會員選單"
                aria-haspopup="menu"
                aria-expanded={
                  accountMenuOpen
                }
                onClick={() =>
                  setAccountMenuOpen(
                    (current) =>
                      !current,
                  )
                }
              >
                <span aria-hidden="true" />
                <span aria-hidden="true" />
                <span aria-hidden="true" />
              </button>

              {accountMenuOpen && (

                <div
                  className="sidebar-account-menu"
                  role="menu"
                >

                  <Link
                    href="/profile"
                    role="menuitem"
                    className="sidebar-account-menu-item"
                    onClick={() => {
                      setAccountMenuOpen(
                        false,
                      );

                      setMobileSidebarOpen(
                        false,
                      );
                    }}
                  >
                    <Icon name="user" />
                    <span>基本資料</span>
                  </Link>

                  <button
                    type="button"
                    role="menuitem"
                    className="sidebar-account-menu-item sidebar-account-menu-item--logout"
                    onClick={
                      handleLogout
                    }
                  >
                    <span
                      className="sidebar-account-logout-icon"
                      aria-hidden="true"
                    >
                      →
                    </span>
                    <span>登出</span>
                  </button>

                </div>

              )}

            </div>

          ) : (

            <Link
              href="/login"
              className="sidebar-account-card"
              onClick={() =>
                setMobileSidebarOpen(
                  false,
                )
              }
            >

              <span className="sidebar-account-copy">

                <strong>
                  登入 BLINK AI
                </strong>

                <small>
                  保存你的膚況與偏好
                </small>

              </span>

              <span
                className="sidebar-account-arrow"
                aria-hidden="true"
              >
                →
              </span>

            </Link>

          )}

          <span className="sidebar-copyright">
            BLINK AI © 2026
          </span>

        </div>

      </aside>

      {/* ===================================================
          Main
      =================================================== */}

      <main
        className={`main-content ${
          isChatPage
            ? "chat-main-content"
            : ""
        }`}
      >

        {!isChatPage && (

          <div className="main-topbar">

            <div className="mini-logo">
              BLINK ♡
            </div>

            <div
              className="topbar-charms"
              aria-hidden="true"
            >

              <span>
                ✦
              </span>

              <span>
                ♡
              </span>

              <span>
                ✦
              </span>

            </div>

            <div className="topbar-pill">
              BLINK AI
            </div>

          </div>

        )}

        {children}

      </main>

    </div>
  );
}
