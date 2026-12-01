export type ChatRequestFlow = "auto" | "product_search" | "skin_record" | "skin_consult";

export function asChatRequestFlow(value: unknown): ChatRequestFlow | undefined {
  return value === "auto" || value === "product_search" ||
    value === "skin_record" || value === "skin_consult" ? value : undefined;
}

export function restoreChatRequestFlow(
  initialFlow: unknown,
  savedFlow: unknown,
  savedRoute: unknown,
): ChatRequestFlow | undefined {
  return asChatRequestFlow(savedFlow) ?? asChatRequestFlow(savedRoute) ??
    asChatRequestFlow(initialFlow);
}

export function nextChatRequestFlow(
  previous: ChatRequestFlow | undefined,
  response: { route?: string; next_flow?: string },
): ChatRequestFlow | undefined {
  // A completed record keeps its display route but releases the next turn to auto.
  return asChatRequestFlow(response.next_flow) ??
    asChatRequestFlow(response.route) ?? previous;
}
