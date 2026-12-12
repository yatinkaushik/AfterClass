import type { InfiniteData, QueryClient } from "@tanstack/react-query";
import type { MatchItem, MessageItem } from "@/types/api";

export async function forgetChatContent(client: QueryClient, matchId: number, messageId?: number, hidden = false) {
  const messages = ["messages", matchId];
  const summary = ["match-summary", matchId];
  await Promise.all([messages, summary, ["message-search"], ["matches"]]
    .map((queryKey) => client.cancelQueries({ queryKey })));

  function redact(item: MessageItem): MessageItem | null {
    if (!messageId || (item.id === messageId && hidden)) return null;
    if (item.id === messageId) return {
      ...item, content: "", voice_url: null, duration_ms: null, edited_at: null, opening_question: null,
      reply: null, profile_context: null, moment_context: null, music: null,
      reactions: {}, my_reaction: null, message_type: "removed", withdrawn: true,
      can_edit: false, can_withdraw: false, is_read: false,
    };
    if (item.reply?.id === messageId) return {
      ...item, reply: { id: messageId, content: null, sender_id: null, message_type: null },
    };
    return item;
  }

  client.setQueryData<InfiniteData<MessageItem[]>>(messages, (data) => data && ({
    ...data, pages: data.pages.map((page) => page.map(redact).filter((item): item is MessageItem => item !== null)),
  }));
  client.setQueriesData<MessageItem | null>({ queryKey: [...messages, "anchor"] }, (data) => data && redact(data));
  client.setQueriesData<InfiniteData<MessageItem[]>>({ queryKey: ["message-search"] }, (data) => data && ({
    ...data, pages: data.pages.map((page) => page.filter(
      (item) => item.match_id !== matchId || Boolean(messageId && item.id !== messageId),
    )),
  }));
  function removePreview(items: MatchItem[]) {
    return messageId
      ? items.map((item) => item.id === matchId ? { ...item, last_message: null } : item)
      : items.filter((item) => item.id !== matchId);
  }
  client.setQueryData<InfiniteData<MatchItem[]>>(["matches", "chat-list"], (data) => data && ({
    ...data, pages: data.pages.map(removePreview),
  }));
  client.setQueryData<MatchItem[]>(["matches"], (data) => data && removePreview(data));
  client.setQueryData<MatchItem | null>(summary, (data) => messageId && data ? { ...data, last_message: null } : null);
  if (!messageId) client.removeQueries({ queryKey: ["chat-context", matchId] });
}
