import { useState, type FormEvent } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { InteractionDialog } from "@/components/InteractionDialog";
import { apiFetch } from "@/lib/api";
import { messageDate } from "@/components/chat/ChatElements";
import type { MessageItem } from "@/types/api";

export function ChatSearch({ matchId, onSelect, onClose }: {
  matchId?: number; onSelect: (matchId: number, messageId: number) => void; onClose: () => void;
}) {
  const [input, setInput] = useState("");
  const [term, setTerm] = useState("");
  const result = useInfiniteQuery({
    queryKey: ["message-search", matchId, term],
    enabled: term.length >= 2,
    gcTime: 0,
    initialPageParam: 0,
    queryFn: ({ signal, pageParam }) => apiFetch<MessageItem[]>(
      "/api/v1/matches/search?" + new URLSearchParams({
        q: term, ...(matchId ? { match_id: String(matchId) } : {}), ...(pageParam ? { before_id: String(pageParam) } : {}),
      }),
      { signal },
    ),
    getNextPageParam: (page) => page.length === 30 ? page.at(-1)?.id : undefined,
  });
  const rows = result.data?.pages.flat();

  function search(event: FormEvent) {
    event.preventDefault();
    setTerm(input.trim());
    if (input.trim() === term) void result.refetch();
  }

  return <InteractionDialog title={matchId ? "Search this conversation" : "Search messages"} onClose={onClose}>
    <form className="chat-search-form" onSubmit={search}>
      <input type="search" aria-label="Message text" value={input} maxLength={100} onChange={(event) => setInput(event.target.value)} />
      <button className="interaction-button" disabled={input.trim().length < 2}>Search</button>
    </form>
    {term && result.isFetching && <p role="status">Searching…</p>}
    {result.isError && <p role="alert">Couldn't search messages. <button className="interaction-button" onClick={() => void result.refetch()}>Try again</button></p>}
    {rows && !rows.length && <p>No visible messages match your search.</p>}
    {rows && <ul className="chat-search-results">
      {rows.map((row) => <li key={row.id}>
        <button className="interaction-button" onClick={() => { onClose(); onSelect(row.match_id, row.id); }}>
          <time>{messageDate(row.created_at).toLocaleDateString([], { dateStyle: "medium" })}</time>
          <span>{row.content}</span>
        </button>
      </li>)}
    </ul>}
    {result.hasNextPage && <button className="interaction-button" onClick={() => void result.fetchNextPage()}>
      More results
    </button>}
  </InteractionDialog>;
}
