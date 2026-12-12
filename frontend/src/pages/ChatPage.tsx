import { useEffect, useState } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { ChevronLeft, MessageCircleHeart, Search } from "lucide-react";
import { Link, useOutletContext, useParams, useLocation, useNavigate } from "react-router-dom";
import { ChatAvatar, messageDate } from "@/components/chat/ChatElements";
import { ChatThread, useHistoryPage } from "@/components/chat/ChatThread";
import { ChatPreferencesEditor } from "@/components/chat/ChatPreferencesEditor";
import { ChatSearch } from "@/components/chat/ChatSearch";
import type { RealtimeChat } from "@/hooks/useWebSocket";
import { apiFetch } from "@/lib/api";
import type { MatchItem, Profile } from "@/types/api";
import "@/styles/chat.css";
import "@/styles/chat-enhanced.css";

import { campusFeatures, useFeatures } from "@/lib/features";

export function ChatPage() {
  const flags = useFeatures();
  const campusChat = campusFeatures.some((feature) => flags[feature]);
  const { matchId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const draft = location.state?.engagementDraft;
  const initialDraft = typeof draft === "string" ? draft.slice(0, 2000) : "";
  const realtime = useOutletContext<RealtimeChat>();
  const [search, setSearch] = useState("");
  const [archive, setArchive] = useState(false);
  const [dialog, setDialog] = useState<"preferences" | "search">();
  const history = useHistoryPage(Number(matchId), realtime);
  const matches = useInfiniteQuery({
    queryKey: ["matches", "chat-list"], initialPageParam: 0,
    queryFn: ({ pageParam, signal }) => apiFetch<MatchItem[]>(
      "/api/v1/matches?limit=100" + (pageParam ? "&before_id=" + pageParam : ""), { signal },
    ),
    getNextPageParam: (page) => page.length === 100 ? Math.min(...page.map((item) => item.id)) : undefined,
    refetchInterval: realtime.connection === "connected" ? false : 8000,
  });
  const { data: me } = useQuery({
    queryKey: ["me"], queryFn: () => apiFetch<Profile>("/api/v1/profile/me"),
  });
  const all = matches.data?.pages.flat() ?? [];
  const inList = all.find((item) => String(item.id) === matchId);
  const direct = useQuery({
    queryKey: ["match-summary", Number(matchId)], enabled: Boolean(matchId && !inList),
    queryFn: ({ signal }) => apiFetch<MatchItem>("/api/v1/matches/" + matchId + "/summary", { signal }),
    retry: false,
  });
  const active = inList ?? (direct.isSuccess ? direct.data : undefined);
  const rows = all.filter(({ other_user, archived }) => Boolean(archived) === archive &&
    other_user.display_name.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()));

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
        <div className="chat-list-actions">
          <button className="interaction-button" type="button" aria-pressed={archive} onClick={() => setArchive(!archive)}>
            {archive ? "Show inbox" : "Archived"}
          </button>
          <button className="interaction-button" type="button" onClick={() => setDialog("search")}>Search messages</button>
        </div>
        <details className="chat-list-extras">
          <summary>{campusChat || flags.blind_match ? "Conversation preferences and campus chats" : "Conversation preferences"}</summary>
          <button className="interaction-button" onClick={() => setDialog("preferences")}>Opening Moves and Match Note</button>
          {(campusChat || flags.blind_match) && <nav aria-label="Other conversation types">
            {campusChat && <Link to="/campus?view=requests">Campus connections</Link>}
            {flags.blind_match && <Link to="/blind-match">Anonymous Blind Match</Link>}
          </nav>}
        </details>
      </header>
      {matches.isPending ? <p className="chat-feedback" role="status">Loading conversations…</p>
        : matches.isError ? <div className="chat-feedback" role="alert">
          <p>Couldn't load conversations.</p>
          <button className="interaction-button" onClick={() => void matches.refetch()}>Try again</button>
        </div> : !rows.length ? <div className="chat-feedback">
          <p>{search.trim() ? "No conversations match your search." : archive ? "No archived conversations yet." : "Your matches will appear here."}</p>
          {search.trim() ? <button className="interaction-button" onClick={() => setSearch("")}>Clear search</button>
            : !archive && <Link className="interaction-button" to="/likes">Go to Likes</Link>}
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
                {row.marked_unread && row.unread_count === 0 && <span className="chat-count">Unread</span>}
                {row.muted && <span>Muted</span>}
                {row.archived && <span>Archived</span>}
                {!row.last_message && <span className="chat-count">New match</span>}
              </span>
            </Link></li>;
          })}
        </ul>}
      {matches.hasNextPage && <button className="interaction-button" disabled={matches.isFetchingNextPage}
        onClick={() => void matches.fetchNextPage()}>Load more conversations</button>}
    </section>
    {matchId && active && me ? <ChatThread history={history} key={active.id} match={active} myId={me.user_id} realtime={realtime} initialDraft={initialDraft} />
      : <section className="chat-placeholder" aria-label="Conversation">
        {matchId && <Link to="/chat" className="interaction-button"><ChevronLeft size={18} aria-hidden="true" /> Back to conversations</Link>}
        <MessageCircleHeart size={34} aria-hidden="true" />
        {matchId ? matches.isPending || direct.isFetching ? <p role="status">Opening conversation…</p>
          : matches.isError ? <button className="interaction-button" onClick={() => void matches.refetch()}>Retry loading conversation</button>
          : <p role="status">{active ? "Opening conversation…" : "This conversation is unavailable."}</p>
          : <><h2>Say hello</h2><p>Choose a conversation to get started.</p></>}
      </section>}
    {dialog === "preferences" && <ChatPreferencesEditor onClose={() => setDialog(undefined)} />}
    {dialog === "search" && <ChatSearch onClose={() => setDialog(undefined)} onSelect={(id, message) =>
      navigate(`/chat/${id}?message=${message}`)} />}
  </div>;
}
