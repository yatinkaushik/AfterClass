import { Fragment, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ChevronLeft, ShieldAlert, Sparkles, UserMinus } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { ChatAvatar, ChatComposer, MessageBubble, messageDate } from "@/components/chat/ChatElements";
import { InteractionDialog } from "@/components/InteractionDialog";
import { SafetyModal } from "@/components/SafetyModal";
import type { RealtimeChat } from "@/hooks/useWebSocket";
import { apiFetch } from "@/lib/api";
import type { MatchItem, MessageItem } from "@/types/api";

const pageSize = 40;
const starters = [
  "What's your favourite place on campus?",
  "What's your most controversial campus opinion?",
  "What's currently on your playlist?",
  "What's your ideal AfterClass plan?",
  "Coffee after lectures?",
];
const games = [
  ["Two truths and a lie", "Two truths and a lie: can you guess which one is made up?"],
  ["Would you rather", "Would you rather have an 8 am lab or a three-hour Saturday seminar?"],
  ["Campus picks", "Quick campus pick: Java Green coffee or Estancia chai?"],
  ["Playlist swap", "Playlist swap: send me one song you would play on the way to class."],
  ["Perfect afternoon", "Pick three things for the perfect afternoon on campus. I'll go next."],
];

type Outgoing = { id: string; content: string; type: "text" | "icebreaker"; error?: string };

export function ChatThread({ match, myId, realtime, initialDraft = "" }: { match: MatchItem; myId: number; realtime: RealtimeChat; initialDraft?: string }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const input = useRef<HTMLTextAreaElement>(null);
  const scroll = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const nearEnd = useRef(true);
  const scrolled = useRef<{ height: number; top: number }>(null);
  const marked = useRef(0);
  const latestTyping = useRef(-Infinity);
  const sending = useRef(false);
  const [draft, setDraft] = useState(initialDraft);
  const [draftType, setDraftType] = useState<Outgoing["type"]>("text");
  const [outbox, setOutbox] = useState<Outgoing[]>([]);
  const [pending, setPending] = useState(false);
  const [jump, setJump] = useState(false);
  const [dialog, setDialog] = useState<"safety" | "unmatch">();
  const [removing, setRemoving] = useState(false);
  const [removeError, setRemoveError] = useState("");
  const [visible, setVisible] = useState(!document.hidden && document.hasFocus());
  const thread = `/api/v1/matches/${match.id}`;
  const history = useInfiniteQuery({
    queryKey: ["messages", match.id],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => apiFetch<MessageItem[]>(`${thread}/messages?limit=${pageSize}${pageParam ? `&before_id=${pageParam}` : ""}`),
    getNextPageParam: (page) => page.length === pageSize ? page[0].id : undefined,
    refetchInterval: realtime.connection === "connected" ? false : 8000,
  });
  const items = history.data?.pages.slice().reverse().flat() ?? [];
  const last = items.at(-1);
  const lastIncoming = items.slice().reverse().find((message) => message.sender_id !== myId);
  const pendingItems = outbox.filter((entry) => !items.some((message) => message.client_id === entry.id));

  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    const visibility = () => setVisible(!document.hidden && document.hasFocus());
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("focus", visibility);
    window.addEventListener("blur", visibility);
    return () => {
      document.removeEventListener("visibilitychange", visibility);
      window.removeEventListener("focus", visibility);
      window.removeEventListener("blur", visibility);
    };
  }, []);

  useLayoutEffect(() => {
    const panel = scroll.current;
    if (!panel) return;
    if (scrolled.current && !history.isFetchingNextPage) {
      panel.scrollTop = scrolled.current.top + panel.scrollHeight - scrolled.current.height;
      scrolled.current = null;
    } else if (nearEnd.current) {
      panel.scrollTop = panel.scrollHeight;
    }
  }, [last?.id, items.length, outbox.length, history.isFetchingNextPage]);

  useEffect(() => {
    if (!visible || jump || history.isError || !lastIncoming || lastIncoming.id <= marked.current) return;
    const id = lastIncoming.id;
    marked.current = id;
    void apiFetch(`${thread}/read/${id}`, { method: "POST" })
      .then(() => client.invalidateQueries({ queryKey: ["matches"] }))
      .catch(() => { if (marked.current === id) marked.current = 0; });
  }, [visible, jump, history.isError, lastIncoming?.id, thread, client, realtime.connection]);

  useEffect(() => {
    const panel = scroll.current;
    if (!panel) return;
    const observer = new ResizeObserver(() => {
      if (nearEnd.current) panel.scrollTop = panel.scrollHeight;
    });
    observer.observe(panel);
    return () => observer.disconnect();
  }, []);

  function toLatest() {
    const panel = scroll.current;
    if (panel) panel.scrollTop = panel.scrollHeight;
    nearEnd.current = true;
    setJump(false);
  }

  function updateDraft(value: string) {
    setDraft(value);
    if (!value.trim()) setDraftType("text");
    if (value.trim() && performance.now() - latestTyping.current > 2500) {
      latestTyping.current = performance.now();
      realtime.sendTyping(match.id);
    }
  }

  function useSuggestion(value: string, button: HTMLButtonElement) {
    button.closest("details")?.removeAttribute("open");
    setDraft(value);
    setDraftType("icebreaker");
    input.current?.focus();
  }

  async function send(entry: Outgoing, newDraft = false) {
    if (sending.current) return;
    sending.current = true;
    setPending(true);
    if (newDraft) {
      setDraft("");
      setDraftType("text");
    }
    setOutbox((previous) => [...previous.filter((item) => item.id !== entry.id), { ...entry, error: undefined }]);
    toLatest();
    try {
      await apiFetch(`${thread}/messages`, {
        method: "POST",
        body: JSON.stringify({ content: entry.content, message_type: entry.type, client_id: entry.id }),
      });
      await Promise.all([
        client.invalidateQueries({ queryKey: ["messages", match.id] }),
        client.invalidateQueries({ queryKey: ["matches"] }),
      ]);
      setOutbox((previous) => previous.filter((item) => item.id !== entry.id));
    } catch (error) {
      setOutbox((previous) => previous.map((item) => item.id === entry.id
        ? { ...item, error: error instanceof Error ? error.message : "Message failed." } : item));
    } finally {
      sending.current = false;
      setPending(false);
    }
  }

  function refreshAfterSafety() {
    for (const key of ["matches", "messages", "likes", "discovery", "secret-crushes"]) {
      void client.invalidateQueries({ queryKey: [key] });
    }
    navigate("/chat", { replace: true });
  }

  async function remove() {
    setRemoving(true);
    setRemoveError("");
    try {
      await apiFetch(thread, { method: "DELETE" });
      setDialog(undefined);
      refreshAfterSafety();
    } catch (error) {
      setRemoveError(error instanceof Error ? error.message : "Couldn't unmatch.");
    } finally {
      setRemoving(false);
    }
  }

  const name = match.other_user.display_name;
  const interest = match.shared_interests?.[0];
  const music = match.shared_music?.[0];
  const interests = interest ? [`What's your favourite thing about ${interest.toLowerCase()}?`, ...starters] : starters;
  const suggestions = music ? ["What would you recommend to someone who also likes " + music + "?", ...interests] : interests;
  const unavailable = history.error && "status" in history.error && history.error.status === 404;
  const origin = match.origin === "secret_crush" ? "Secret Crush match"
    : match.origin === "blind_match" ? "Blind Match reveal"
    : match.origin === "weekly_pick" ? "Weekly Pick match" : "Campus match";

  return <section className="chat-thread" aria-label={`Conversation with ${name}`}>
    <header className="chat-thread-header">
      <Link className="chat-icon" aria-label="Back to conversations" to="/chat"><ChevronLeft aria-hidden="true" size={20} /></Link>
      <ChatAvatar name={name} photo={match.other_user.photos[0]?.thumb_url} />
      <div className="chat-person"><h2 ref={heading} tabIndex={-1}>{name}</h2><p>{origin}</p></div>
      <button className="chat-icon" aria-label="Unmatch" onClick={() => { setRemoveError(""); setDialog("unmatch"); }}>
        <UserMinus size={18} aria-hidden="true" />
      </button>
      <button className="chat-icon" aria-label="Block or report" onClick={() => setDialog("safety")}>
        <ShieldAlert size={19} aria-hidden="true" />
      </button>
    </header>
    <div className="chat-connection" role="status">
      {realtime.connection === "connected" ? "Live updates connected" :
        realtime.connection === "connecting" ? "Connecting live updates…" : "Reconnecting live updates…"}
    </div>
    <div className="chat-history" ref={scroll} tabIndex={0} aria-label="Message history"
      onScroll={({ currentTarget: panel }) => {
        nearEnd.current = panel.scrollHeight - panel.scrollTop - panel.clientHeight < 72;
        setJump(!nearEnd.current);
      }}>
      {history.isPending ? <p className="chat-feedback" role="status">Loading messages…</p>
        : history.isError ? <div className="chat-feedback" role="alert">
          {unavailable ? "This conversation is unavailable." : "Couldn't load messages."}
          {!unavailable && <button className="interaction-button" onClick={() => void history.refetch()}>Try again</button>}
        </div> : <>
          {history.hasNextPage && <button className="interaction-button chat-older"
            disabled={history.isFetchingNextPage} onClick={() => {
              const panel = scroll.current;
              if (panel) scrolled.current = { height: panel.scrollHeight, top: panel.scrollTop };
              void history.fetchNextPage();
            }}>{history.isFetchingNextPage ? "Loading earlier messages…" : "Load earlier messages"}</button>}
          {!items.length && <div className="chat-first">
            <Sparkles aria-hidden="true" size={26} />
            <h3>You and {name.split(" ")[0]} matched!</h3>
            <p>Say hello or try a conversation starter below.</p>
          </div>}
          <ol className="chat-messages">
            {items.map((message, index) => {
              const day = messageDate(message.created_at).toDateString();
              return <Fragment key={message.id}>
                {(index === 0 || day !== messageDate(items[index - 1].created_at).toDateString()) &&
                  <li className="chat-day">{messageDate(message.created_at).toLocaleDateString([], { dateStyle: "medium" })}</li>}
                <MessageBubble content={message.content} time={message.created_at} mine={message.sender_id === myId}
                  status={message.sender_id === myId && (message.is_read || message.id === last?.id)
                    ? (message.is_read ? "Read" : "Sent") : undefined} />
              </Fragment>;
            })}
            {pendingItems.map((entry) => <MessageBubble key={entry.id} content={entry.content} mine
              status={entry.error ? `Failed: ${entry.error}` : "Sending…"} retry={entry.error && !pending ? () => void send(entry) : undefined} />)}
          </ol>
        </>}
    </div>
    {jump && <button className="interaction-button chat-jump" onClick={toLatest}><ArrowDown size={16} aria-hidden="true" /> Latest</button>}
    {!unavailable && <div className="chat-bottom">
      {realtime.typing === match.id && <p className="chat-typing" role="status">{name.split(" ")[0]} is typing…</p>}
      <details className="chat-starters">
        <summary><Sparkles size={15} aria-hidden="true" /> Conversation starters and games</summary>
        <div>
          {suggestions.map((value) => <button key={value} type="button" disabled={!!draft.trim()}
            onClick={(event) => useSuggestion(value, event.currentTarget)}>{value}</button>)}
          {games.map(([label, value]) => <button key={label} type="button" disabled={!!draft.trim()}
            onClick={(event) => useSuggestion(value, event.currentTarget)}>{label}</button>)}
        </div>
      </details>
      <ChatComposer draft={draft} onChange={updateDraft} pending={pending} input={input}
        onSend={() => void send({ id: crypto.randomUUID(), content: draft.trim(), type: draftType }, true)} />
    </div>}
    {dialog === "safety" && <SafetyModal targetUserId={match.other_user.user_id} targetName={name}
      onClose={() => setDialog(undefined)} onActionComplete={(action) => { if (action === "block") refreshAfterSafety(); }} />}
    {dialog === "unmatch" && <InteractionDialog title={`Unmatch ${name}?`} closeable={!removing}
      onClose={() => setDialog(undefined)}>
      <p>This closes the conversation for both of you.</p>
      {removeError && <p role="alert">{removeError}</p>}
      <div className="like-actions">
        <button className="interaction-button" disabled={removing} onClick={() => setDialog(undefined)}>Cancel</button>
        <button className="interaction-button primary" disabled={removing} onClick={() => void remove()}>Confirm unmatch</button>
      </div>
    </InteractionDialog>}
  </section>;
}
