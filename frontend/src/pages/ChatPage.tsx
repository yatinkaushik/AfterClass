import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, MessageCircleHeart, Search } from "lucide-react";
import { Link, useOutletContext, useParams, useLocation, useNavigate } from "react-router-dom";
import { ChatAvatar, messageDate } from "@/components/chat/ChatElements";
import { ChatThread } from "@/components/chat/ChatThread";
import type { RealtimeChat } from "@/hooks/useWebSocket";
import { apiFetch } from "@/lib/api";
import type { MatchItem, Profile } from "@/types/api";
import "@/styles/chat.css";

export function ChatPage() {
  const { matchId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const draft = location.state?.engagementDraft;
  const initialDraft = typeof draft === "string" ? draft.slice(0, 2000) : "";
  const realtime = useOutletContext<RealtimeChat>();
  const [search, setSearch] = useState("");
  const matches = useQuery({
    queryKey: ["matches"], queryFn: () => apiFetch<MatchItem[]>("/api/v1/matches"),
    refetchInterval: realtime.connection === "connected" ? 30_000 : 8000,
  });
  const { data: me } = useQuery({
    queryKey: ["me"], queryFn: () => apiFetch<Profile>("/api/v1/profile/me"),
  });
  const active = matches.data?.find((item) => String(item.id) === matchId);
  const rows = matches.data?.filter(({ other_user }) =>
    other_user.display_name.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase())) ?? [];

  useEffect(() => {
    if (active && me && initialDraft) navigate(location.pathname, { replace: true, state: null });
  }, [active, me, initialDraft, location.pathname, navigate]);

  useEffect(() => {
    if (!matchId) return;
    const viewport = window.visualViewport;
    if (!viewport) return;
    const root = document.documentElement;
    function resize() {
      root.style.setProperty("--chat-viewport-height", `${viewport!.height}px`);
      root.style.setProperty("--chat-viewport-top", `${viewport!.offsetTop}px`);
    }
    resize();
    viewport.addEventListener("resize", resize);
    viewport.addEventListener("scroll", resize);
    return () => {
      viewport.removeEventListener("resize", resize);
      viewport.removeEventListener("scroll", resize);
      root.style.removeProperty("--chat-viewport-height");
      root.style.removeProperty("--chat-viewport-top");
    };
  }, [matchId]);

  return <div className={`chat-shell ${matchId ? "chat-selected" : ""}`}>
    <section className="chat-list" aria-label="Conversations">
      <header>
        <h1>Chats</h1>
        <label className="chat-search">
          <Search size={17} aria-hidden="true" />
          <input type="search" aria-label="Search conversations" placeholder="Search conversations" value={search} onChange={(event) => setSearch(event.target.value)} />
        </label>
      </header>
      {matches.isPending ? <p className="chat-feedback" role="status">Loading conversations…</p>
        : matches.isError ? <div className="chat-feedback" role="alert">
          <p>Couldn't load conversations.</p>
          <button className="interaction-button" onClick={() => void matches.refetch()}>Try again</button>
        </div> : !rows.length ? <div className="chat-feedback">
          <p>{search.trim() ? "No conversations match your search." : "Your matches will appear here."}</p>
          {search.trim() ? <button className="interaction-button" onClick={() => setSearch("")}>Clear search</button>
            : <Link className="interaction-button" to="/likes">Go to Likes</Link>}
        </div> : <ul className="chat-list-rows">
          {rows.map((row) => {
            const name = row.other_user.display_name;
            const date = messageDate(row.last_message_at ?? row.created_at);
            return <li key={row.id}><Link to={`/chat/${row.id}`} aria-current={row.id === active?.id ? "page" : undefined}>
              <ChatAvatar name={name} photo={row.other_user.photos[0]?.thumb_url} />
              <span className="chat-row-main"><strong>{name}</strong>
                <span>{row.last_message || (row.origin === "secret_crush" ? "Secret Crush match" : "Say hello")}</span>
              </span>
              <span className="chat-row-meta">
                <time dateTime={date.toISOString()}>{date.toDateString() === new Date().toDateString()
                  ? date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })
                  : date.toLocaleDateString([], { month: "short", day: "numeric" })}</time>
                {row.unread_count > 0 && <span className="chat-count" aria-label={`${row.unread_count} unread messages`}>{row.unread_count}</span>}
                {!row.last_message && <span className="chat-count">New match</span>}
              </span>
            </Link></li>;
          })}
        </ul>}
    </section>
    {matchId && active && me ? <ChatThread key={active.id} match={active} myId={me.user_id} realtime={realtime} initialDraft={initialDraft} />
      : <section className="chat-placeholder" aria-label="Conversation">
        {matchId && <Link to="/chat" className="interaction-button"><ChevronLeft size={18} aria-hidden="true" /> Back to conversations</Link>}
        <MessageCircleHeart size={34} aria-hidden="true" />
        {matchId ? matches.isPending ? <p role="status">Opening conversation…</p>
          : matches.isError ? <button className="interaction-button" onClick={() => void matches.refetch()}>Retry loading conversation</button>
          : <p role="status">{active ? "Opening conversation…" : "This conversation is unavailable."}</p>
          : <><h2>Say hello</h2><p>Choose a conversation to get started.</p></>}
      </section>}
  </div>;
}
