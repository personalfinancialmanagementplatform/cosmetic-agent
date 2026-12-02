// An entry URL is a one-time command, not a command to replay on remount.
export function claimChatEntry(storage: Storage, userId: string, conversationId: string, message: string): boolean {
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
