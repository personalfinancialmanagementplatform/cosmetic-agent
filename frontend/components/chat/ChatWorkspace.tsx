"use client";

import { Fragment } from "react";
import CustomerQuiz from "@/components/CustomerQuiz";
import {
  getAssistantRoleLabel,
  SKIN_RECORD_ENTRY_PROMPT,
  SKIN_RECORD_QUICK_REPLIES,
  shouldShowDateDivider,
  formatMessageDateLabel,
  formatMessageTime,
  isNumericSeverityQuickReplies,
  isFaceZoneQuickReplyGroup,
  uniqueQuickReplies,
} from "@/lib/chat/message-history";
import {
  ReadableAssistantMessage,
  renderMessageContent,
} from "@/components/chat/MessageContent";
import { SeveritySlider } from "@/components/chat/SeveritySlider";
import { useChatSession } from "@/hooks/use-chat-session";

export function ChatWorkspace() {
  const {
    config,
    activeAssistantRoute,
    isLoading,
    handleEndChat,
    newConversationError,
    messageAreaRef,
    messages,
    flow,
    newConversationRequested,
    isDraftConversation,
    autoSent,
    handleRegenerate,
    isGenerationActive,
    conversationBlocked,
    cancelGeneration,
    handleOption,
    sendQuickReply,
    quickReplySelections,
    toggleQuickReplySelection,
    submitQuickReplySelection,
    showCustomerQuiz,
    setQuizCompleted,
    handleSubmit,
    input,
    setInput,
    conversationInitializing,
  } = useChatSession();
  return (
    <main className="pure-chat-page">
      <section className="retro-chat-panel">
        {/* =========================
            Header
        ========================== */}

        <header className="chat-panel-header">
          <div className="chat-assistant">
            <div className="chat-avatar" aria-hidden="true">
              <img src="/blink-ai-chat-avatar.png" alt="" />
            </div>

            <div>
              <h1>{config.assistantName}</h1>

              <p className="assistant-role-status">
                {getAssistantRoleLabel(activeAssistantRoute)}
              </p>
            </div>
          </div>

          <button
            type="button"
            className="end-chat-button"
            disabled={isLoading}
            aria-busy={isLoading}
            onClick={() => void handleEndChat()}
          >
            ＋ 新對話
          </button>
          {newConversationError && (
            <p className="chat-navigation-error" role="alert">
              {newConversationError}
            </p>
          )}
        </header>

        {/* =========================
            Message Area
        ========================== */}

        <div className="chat-message-area" ref={messageAreaRef}>
          {messages
            .filter(
              (message) =>
                !(
                  message.id === "initial-greeting" &&
                  flow === "skin_record" &&
                  (newConversationRequested ||
                    isDraftConversation ||
                    autoSent.current)
                ),
            )
            .map((message) =>
              flow === "skin_record" &&
              message.role === "assistant" &&
              message.content.trim() === SKIN_RECORD_ENTRY_PROMPT &&
              !(message.quickReplies && message.quickReplies.length)
                ? {
                    ...message,
                    quickReplies: SKIN_RECORD_QUICK_REPLIES,
                  }
                : message,
            )
            .map((message, messageIndex) => (
              <Fragment key={message.id}>
                {message.created_at &&
                  shouldShowDateDivider(messages, messageIndex) && (
                    <div
                      className="chat-date-divider"
                      role="separator"
                      aria-label={formatMessageDateLabel(message.created_at)}
                    >
                      <span>{formatMessageDateLabel(message.created_at)}</span>
                    </div>
                  )}

                <div className={`chat-row chat-row--${message.role}`}>
                  {message.role === "assistant" && (
                    <div className="message-avatar" aria-hidden="true">
                      <img src="/blink-ai-chat-avatar.png" alt="" />
                    </div>
                  )}

                  <div className={`chat-bubble chat-bubble--${message.role}`}>
                    {message.id === "loading-indicator" ? (
                      <span
                        className="chat-thinking-status"
                        role="status"
                        aria-live="polite"
                      >
                        {message.content.replace(/\.{3}$/, "")}
                        <span className="chat-thinking-dots" aria-hidden="true">
                          <span />
                          <span />
                          <span />
                        </span>
                      </span>
                    ) : message.role === "assistant" ? (
                      <ReadableAssistantMessage
                        content={message.content}
                        products={message.products}
                      />
                    ) : (
                      renderMessageContent(message.content)
                    )}

                    {message.created_at &&
                      !Number.isNaN(Date.parse(message.created_at)) && (
                        <time
                          className="chat-message-time"
                          dateTime={message.created_at}
                        >
                          {formatMessageTime(message.created_at)}
                        </time>
                      )}

                    {message.role === "assistant" &&
                    messages.some((item) => item.role === "user") &&
                    messageIndex ===
                      messages.findLastIndex(
                        (item) => item.role === "assistant",
                      ) ? (
                      <div
                        className="chat-message-actions"
                        aria-label="AI 回覆操作"
                      >
                        <button
                          type="button"
                          className="chat-message-action chat-message-action--regenerate"
                          onClick={handleRegenerate}
                          disabled={isGenerationActive || conversationBlocked}
                          aria-label="重新生成"
                          title="重新生成"
                        >
                          <svg
                            viewBox="0 0 24 24"
                            aria-hidden="true"
                            focusable="false"
                          >
                            <path d="M20 7h-4V3" />
                            <path d="M20 7a8 8 0 0 0-13.7-2.8L4 7" />
                            <path d="M4 17h4v4" />
                            <path d="M4 17a8 8 0 0 0 13.7 2.8L20 17" />
                          </svg>
                        </button>
                        {isGenerationActive ? (
                          <button
                            type="button"
                            className="chat-message-action chat-message-action--cancel"
                            onClick={cancelGeneration}
                            aria-label="取消生成"
                            title="取消生成"
                          >
                            <svg
                              viewBox="0 0 24 24"
                              aria-hidden="true"
                              focusable="false"
                            >
                              <path d="M6 6l12 12M18 6 6 18" />
                            </svg>
                          </button>
                        ) : null}
                      </div>
                    ) : null}

                    {/* =========================
                      Tracking Cards
                  ========================== */}

                    {message.role === "assistant" &&
                      message.cards &&
                      message.cards.length > 0 &&
                      !isNumericSeverityQuickReplies(message.quickReplies) && (
                        <div
                          className="tracking-card-stack"
                          aria-label="膚況互動字卡"
                        >
                          {message.cards.map((card, cardIndex) => (
                            <section
                              className={`tracking-card tracking-card-${card.type}`}
                              key={`${card.type}-${card.title}-${cardIndex}`}
                            >
                              <span className="tracking-card-kicker">
                                {card.type === "choice" ? "CHOOSE" : "REVIEW"}
                              </span>

                              <h3>{card.title}</h3>

                              {card.type === "choice" ? (
                                <div className="tracking-card-options">
                                  {card.options.map((option) => (
                                    <button
                                      key={`${option.label}-${option.value}`}
                                      type="button"
                                      disabled={isLoading}
                                      onClick={() =>
                                        handleOption(option.label, option.value)
                                      }
                                    >
                                      {option.label}
                                    </button>
                                  ))}
                                </div>
                              ) : (
                                <>
                                  <dl className="tracking-summary-fields">
                                    {card.fields.map((field) => (
                                      <div
                                        key={`${field.label}-${field.value}`}
                                      >
                                        <dt>{field.label}</dt>

                                        <dd>{field.value}</dd>
                                      </div>
                                    ))}
                                  </dl>

                                  <div className="tracking-card-actions">
                                    {card.actions.map((action) => (
                                      <button
                                        key={`${action.label}-${action.value}`}
                                        type="button"
                                        className={
                                          action.value === "確認"
                                            ? "is-primary"
                                            : ""
                                        }
                                        disabled={isLoading}
                                        onClick={() =>
                                          handleOption(
                                            action.label,
                                            action.value,
                                          )
                                        }
                                      >
                                        {action.label}
                                      </button>
                                    ))}
                                  </div>
                                </>
                              )}
                            </section>
                          ))}
                        </div>
                      )}

                    {/* =========================
                      Quick Replies
                  ========================== */}

                    {message.role === "assistant" &&
                      message.quickReplies &&
                      message.quickReplies.length > 0 &&
                      (message.quickReplies
                        .map((quickReply) => quickReply.label)
                        .join(",") === "1,2,3,4,5" ? (
                        <SeveritySlider
                          disabled={isLoading}
                          onSubmit={(percentage) => {
                            const severity = Math.min(
                              5,
                              Math.max(1, Math.ceil(percentage / 20)),
                            );

                            const clientMessageId = crypto.randomUUID();
                            const displayMessage = `嚴重程度 ${percentage}%`;
                            const requestContent = String(severity);

                            void sendQuickReply(
                              requestContent,
                              displayMessage,
                              clientMessageId,
                            );
                          }}
                        />
                      ) : isFaceZoneQuickReplyGroup(message.quickReplies) ? (
                        <div className="quick-replies quick-replies--multi">
                          <p className="quick-replies__hint">
                            請直接點選下方固定部位，可以複選
                          </p>

                          {uniqueQuickReplies(message.quickReplies).map(
                            (quickReply) => {
                              const selected = (
                                quickReplySelections[message.id] ?? []
                              ).includes(quickReply.value);

                              return (
                                <button
                                  key={quickReply.value}
                                  type="button"
                                  className={
                                    selected
                                      ? "quick-reply-option is-selected"
                                      : "quick-reply-option"
                                  }
                                  aria-pressed={selected}
                                  disabled={isLoading}
                                  onClick={() =>
                                    toggleQuickReplySelection(
                                      message.id,
                                      quickReply.value,
                                    )
                                  }
                                >
                                  {quickReply.label}
                                </button>
                              );
                            },
                          )}

                          <button
                            type="button"
                            className="quick-reply-submit"
                            disabled={
                              isLoading ||
                              (quickReplySelections[message.id] ?? [])
                                .length === 0
                            }
                            onClick={() =>
                              submitQuickReplySelection(
                                message.id,
                                message.quickReplies ?? [],
                              )
                            }
                          >
                            就記這些部位（
                            {(quickReplySelections[message.id] ?? []).length}）
                          </button>
                        </div>
                      ) : (
                        <div
                          className="quick-replies"
                          style={{
                            display: "flex",

                            flexWrap: "wrap",

                            gap: "8px",

                            marginTop: "12px",
                          }}
                        >
                          {uniqueQuickReplies(message.quickReplies).map(
                            (quickReply) => (
                              <button
                                key={quickReply.value}
                                type="button"
                                disabled={isLoading}
                                onClick={() =>
                                  handleOption(
                                    quickReply.label,
                                    quickReply.value,
                                    quickReply.action,
                                  )
                                }
                                style={{
                                  padding: "6px 14px",

                                  borderRadius: "16px",

                                  border: "1px solid #b48ead",

                                  background: "#fff",

                                  color: "#6b4f7a",

                                  cursor: "pointer",

                                  fontSize: "14px",
                                }}
                              >
                                {isNumericSeverityQuickReplies(
                                  message.quickReplies,
                                ) && /^[1-5]｜/.test(quickReply.label) ? (
                                  <>
                                    <span
                                      style={{
                                        color:
                                          Number(quickReply.value) <= 2
                                            ? "#B8860B"
                                            : Number(quickReply.value) === 3
                                              ? "#C65B14"
                                              : "#B3261E",
                                      }}
                                    >
                                      {quickReply.value}
                                    </span>
                                    {quickReply.label.slice(1)}
                                  </>
                                ) : (
                                  quickReply.label
                                )}
                              </button>
                            ),
                          )}
                        </div>
                      ))}
                  </div>
                </div>
              </Fragment>
            ))}

          {/* =========================
              Customer Quiz

              Quiz 完成後不會立刻消失。

              等使用者開始下一個正常對話時，
              才由 handleSubmit 關閉。
          ========================== */}

          {flow === "customer_quiz" && showCustomerQuiz ? (
            <CustomerQuiz onCompletedChange={setQuizCompleted} />
          ) : null}
        </div>

        {/* =========================
            Input Form
        ========================== */}

        <form className="chat-input-form" onSubmit={handleSubmit}>
          <textarea
            onKeyDown={(event) => {
              if (
                event.key === "Enter" &&
                !event.shiftKey &&
                !event.nativeEvent.isComposing
              ) {
                event.preventDefault();

                event.currentTarget.form?.requestSubmit();
              }
            }}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            disabled={
              isLoading || conversationInitializing || conversationBlocked
            }
            placeholder={
              conversationInitializing
                ? "正在建立新對話…"
                : conversationBlocked
                  ? "此對話已額滿，請開新對話"
                  : flow === "customer_quiz" && !showCustomerQuiz
                    ? "回覆後開始測驗..."
                    : "請輸入您的需求"
            }
            rows={1}
          />

          <button
            type={isGenerationActive ? "button" : "submit"}
            className={
              isGenerationActive
                ? "chat-send-button chat-send-button--generation"
                : "chat-send-button"
            }
            aria-label={isGenerationActive ? "停止生成" : "傳送訊息"}
            title={isGenerationActive ? "停止生成" : "傳送訊息"}
            onClick={
              isGenerationActive
                ? (event) => {
                    event.preventDefault();
                    cancelGeneration();
                  }
                : undefined
            }
            disabled={
              conversationInitializing ||
              conversationBlocked ||
              (!isGenerationActive && !input.trim())
            }
          >
            {isGenerationActive ? (
              <span className="chat-send-stop-icon" aria-hidden="true" />
            ) : (
              "➤"
            )}
          </button>
        </form>
      </section>
    </main>
  );
}
