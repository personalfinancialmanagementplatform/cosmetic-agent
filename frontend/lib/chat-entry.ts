// History readiness belongs to an exact member + conversation, not a prior render.
export function canSendChatEntry(input: {
  userId: string;
  conversationId: string;
  historyLoaded: boolean;
  loadedConversationId: string;
  loadedHistoryKey: string;
  chatHistoryKey: string;
  newConversationRequested: boolean;
  generationActive: boolean;
}): boolean {
  return (
    Boolean(input.userId && input.conversationId) &&
    input.historyLoaded &&
    !input.newConversationRequested &&
    !input.generationActive &&
    input.loadedConversationId === input.conversationId &&
    input.loadedHistoryKey === input.chatHistoryKey
  );
}

// An entry URL is a one-time command, not a command to replay on remount.
export function claimChatEntry(
  storage: Storage,
  userId: string,
  conversationId: string,
  message: string,
): boolean {
  const key = `blink_chat_pending_v1:entry:${userId}:${conversationId}`;
  try {
    if (storage.getItem(key) !== null) return false;
    storage.setItem(key, message);
    return true;
  } catch {
    // Without persistent admission, let the user send explicitly instead.
    return false;
  }
}
