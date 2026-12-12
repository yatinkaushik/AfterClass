import { Fragment, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ChevronLeft, Ellipsis, Gamepad2, Mic, Music2, ShieldAlert, Sparkles, UserMinus } from "lucide-react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ChatAvatar, ChatComposer, MessageBubble, messageDate } from "@/components/chat/ChatElements";
import { ChatSearch } from "@/components/chat/ChatSearch";
import { ChatVoiceRecorder } from "@/components/chat/ChatVoiceRecorder";
import { ConversationMessage, quotedText, reactions } from "@/components/chat/ConversationMessage";
import { forgetChatContent } from "@/components/chat/chatCache";
import { GameShelf, GamesHub } from "@/components/games/GamesHub";
import { InteractionDialog } from "@/components/InteractionDialog";
import { SafetyModal } from "@/components/SafetyModal";
import { ShareMusicDialog } from "@/components/experiences/MusicControls";
import type { RealtimeChat } from "@/hooks/useWebSocket";
import { apiFetch } from "@/lib/api";
import type { ConversationContext, MatchItem, MessageItem, OpeningMove, Reaction } from "@/types/api";

const pageSize = 40;
const starters = [
  "What's your favourite place on campus?",
  "What's your most controversial campus opinion?",
  "What's currently on your playlist?",
  "What's your ideal AfterClass plan?",
  "Coffee after lectures?",
];
const quickStarters = [
  ["Campus picks", "Quick campus pick: Java Green coffee or Estancia chai?"],
  ["Playlist swap", "Playlist swap: send me one song you would play on the way to class."],
  ["Perfect afternoon", "Pick three things for the perfect afternoon on campus. I'll go next."],
];

type Outgoing = { id: string; content: string; type: "text" | "icebreaker"; error?: string; replyId?: number; openingId?: string };

import { conversationFeatures, useFeatures } from "@/lib/features";

export function useHistoryPage(matchId: number, realtime: RealtimeChat) {
  return useInfiniteQuery({
    queryKey: ["messages", matchId],
    enabled: Number.isSafeInteger(matchId) && matchId > 0,
    initialPageParam: 0,
    queryFn: async ({ pageParam, signal }) => {
      const started = performance.now();
      const controller = new AbortController();
      const abort = () => controller.abort();
      signal.addEventListener("abort", abort);
      const timeout = window.setTimeout(abort, 8000);
      try {
        return await apiFetch<MessageItem[]>(`/api/v1/matches/${matchId}/messages?limit=${pageSize}${pageParam ? `&before_id=${pageParam}` : ""}`, { signal: controller.signal });
      } finally {
        signal.removeEventListener("abort", abort);
        window.clearTimeout(timeout);
        const ms = Math.round(performance.now() - started);
        if (ms > 1500) console.debug("Slow chat history (ms)", ms, navigator.onLine);
      }
    },
    retry: false,
    refetchOnMount: "always",
    getNextPageParam: (page) => page.length === pageSize ? page[0].id : undefined,
    refetchInterval: realtime.connection === "connected" ? false : 8000,
  });
}

export function ChatThread({ history, match, myId, realtime, initialDraft = "" }: { history: ReturnType<typeof useHistoryPage>; match: MatchItem; myId: number; realtime: RealtimeChat; initialDraft?: string }) {
  const flags = useFeatures();
  const gamesAvailable = conversationFeatures.some((feature) => flags[feature]);
  const client = useQueryClient();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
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
  const [dialog, setDialog] = useState<"safety" | "unmatch" | "settings" | "search" | "actions" | "delete" | "report">();
  const [removing, setRemoving] = useState(false);
  const [removeError, setRemoveError] = useState("");
  const [visible, setVisible] = useState(!document.hidden && document.hasFocus());
  const [actionId, setActionId] = useState<number>();
  const [replyId, setReplyId] = useState<number>();
  const [opening, setOpening] = useState<OpeningMove>();
  const [editing, setEditing] = useState<{ id: number; previous: string }>();
  const [recording, setRecording] = useState(false);
  const [deleteEveryone, setDeleteEveryone] = useState(false);
  const [actionError, setActionError] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const [games, setGames] = useState<string | true>();
  const [shareMusic, setShareMusic] = useState(false);
  const musicTrigger = useRef<HTMLButtonElement>(null);
  const thread = `/api/v1/matches/${match.id}`;

  const items = [...new Map(history.data?.pages.slice().reverse().flat().map(row => [row.id, row])).values()]
    .sort((a, b) => a.id - b.id);
  const anchorId = Number(params.get("message")) || undefined;
  const anchorInPage = items.find((message) => message.id === anchorId);
  const anchor = useQuery({
    queryKey: ["messages", match.id, "anchor", anchorId],
    enabled: Boolean(anchorId && history.isSuccess && !anchorInPage),
    queryFn: ({ signal }) => apiFetch<MessageItem>(thread + "/messages/" + anchorId, { signal }),
    gcTime: 0,
    retry: false,
  });
  const context = useQuery({
    queryKey: ["chat-context", match.id], enabled: history.isSuccess,
    queryFn: ({ signal }) => apiFetch<ConversationContext>(thread + "/context", { signal }),
  });
  const actionMessage = items.find((message) => message.id === actionId) ?? (anchor.data?.id === actionId ? anchor.data : undefined);
  const replyMessage = items.find((message) => message.id === replyId) ?? (anchor.data?.id === replyId ? anchor.data : undefined);
  const last = items.at(-1);
  const lastIncoming = items.slice().reverse().find((message) => message.sender_id !== myId && !message.withdrawn)
    ?? (match.marked_unread ? last : undefined);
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
    if (!visible || jump || anchorId || history.isError || !lastIncoming || lastIncoming.id <= marked.current) return;
    const id = lastIncoming.id;
    marked.current = id;
    void apiFetch(`${thread}/read/${id}`, { method: "POST" })
      .then(() => client.invalidateQueries({ queryKey: ["matches"] }))
      .catch(() => { if (marked.current === id) marked.current = 0; });
  }, [visible, jump, anchorId, history.isError, lastIncoming?.id, thread, client, realtime.connection]);

  useEffect(() => {
    if (!anchorId || (!anchorInPage && !anchor.data)) return;
    const element = document.getElementById("chat-message-" + anchorId);
    element?.scrollIntoView({ block: "center" });
    element?.focus({ preventScroll: true });
  }, [anchorId, Boolean(anchorInPage), Boolean(anchor.data)]);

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
    if (anchorId) setParams({}, { replace: true });
    const panel = scroll.current;
    if (panel) panel.scrollTop = panel.scrollHeight;
    nearEnd.current = true;
    setJump(false);
  }

  function jumpTo(id: number) {
    nearEnd.current = false;
    setParams({ message: String(id) }, { replace: true });
  }

  function showActions(id: number) {
    setActionError("");
    setActionId(id);
    setDialog("actions");
  }

  function closeDialog() {
    setDialog(undefined);
    setActionError("");
  }

  async function refresh() {
    await Promise.all(["messages", "matches", "match-summary", "message-search", "chat-context", "notifications"]
      .map((key) => client.invalidateQueries({ queryKey: [key] })));
  }

  async function change(path: string, method: string, body?: unknown, completed?: () => void, removeId?: number) {
    setActionBusy(true);
    setActionError("");
    try {
      await apiFetch(thread + path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
      if (removeId) await forgetChatContent(client, match.id, removeId, !deleteEveryone);
      await refresh();
      completed?.();
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Couldn’t update the conversation.");
    } finally {
      setActionBusy(false);
    }
  }

  function edit(message: MessageItem) {
    setEditing({ id: message.id, previous: draft });
    setDraft(message.content);
    setOpening(undefined);
    setReplyId(undefined);
    closeDialog();
    requestAnimationFrame(() => input.current?.focus());
  }

  function confirmDelete(everyone: boolean) {
    setDeleteEveryone(everyone);
    setDialog("delete");
  }

  function submit() {
    if (editing) {
      const previous = editing.previous;
      void change("/messages/" + editing.id, "PATCH", { content: draft }, () => {
        setEditing(undefined);
        setDraft(previous);
      });
      return;
    }
    void send({ id: crypto.randomUUID(), content: draft.trim(), type: draftType,
      replyId: replyMessage && !replyMessage.withdrawn ? replyMessage.id : undefined, openingId: opening?.id }, true);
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
      setReplyId(undefined);
      setOpening(undefined);
    }
    setOutbox((previous) => [...previous.filter((item) => item.id !== entry.id), { ...entry, error: undefined }]);
    toLatest();
    try {
      await apiFetch(`${thread}/messages`, {
        method: "POST",
        body: JSON.stringify({ content: entry.content, message_type: entry.type, client_id: entry.id,
          reply_to_id: entry.replyId, opening_move_id: entry.openingId }),
      });
      await client.invalidateQueries({ queryKey: ["messages", match.id] }, { cancelRefetch: false });
      void client.invalidateQueries({ queryKey: ["matches"] }, { cancelRefetch: false });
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
    for (const key of ["matches", "messages", "match-summary", "message-search", "chat-context", "likes", "discovery", "secret-crushes"]) {
      void client.invalidateQueries({ queryKey: [key] });
    }
    navigate("/chat", { replace: true });
  }

  async function remove() {
    setRemoving(true);
    setRemoveError("");
    try {
      await apiFetch(thread, { method: "DELETE" });
      await forgetChatContent(client, match.id);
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
  const interests = interest ? [`What's your favourite thing about ${interest.toLowerCase()}?`, ...starters] : starters;
  const suggestions = context.data?.starters ?? interests;
  const unavailable = history.error && "status" in history.error && history.error.status === 404;
  const origin = match.origin === "secret_crush" ? "Secret Crush match"
    : match.origin === "blind_match" && flags.blind_match ? "Blind Match reveal"
    : match.origin === "weekly_pick" && flags.weekly_pick ? "Weekly Pick match" : "Romantic match";

  return <section className="chat-thread" aria-label={`Conversation with ${name}`}>
    <header className="chat-thread-header">
      <Link className="chat-icon" aria-label="Back to conversations" to="/chat"><ChevronLeft aria-hidden="true" size={20} /></Link>
      <ChatAvatar name={name} photo={match.other_user.photos[0]?.thumb_url} />
      <div className="chat-person"><h2 ref={heading} tabIndex={-1}>{name}</h2><p>{origin}</p></div>
      {gamesAvailable && !unavailable && <button className="chat-icon chat-games-button" aria-label="Open conversation games"
        title="Conversation games" onClick={() => setGames(true)}><Gamepad2 size={21} aria-hidden="true" /></button>}
      <button className="chat-icon" aria-label="Conversation options" onClick={() => { setActionError(""); setDialog("settings"); }}>
        <Ellipsis size={20} aria-hidden="true" />
      </button>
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
          {!!context.data && (context.data.other.match_note || context.data.other.opening_moves.length > 0
            || context.data.mine.opening_moves.length > 0) && <details className="chat-intro" open={items.length === 0 || undefined}>
            <summary>Opening Moves{context.data.other.match_note ? " and Match Note" : ""}</summary>
            {context.data.other.match_note && <blockquote><strong>{name}’s Match Note</strong>{context.data.other.match_note}</blockquote>}
            {[...context.data.other.opening_moves, ...context.data.mine.opening_moves].map((move) =>
              <button type="button" className="interaction-button" disabled={!!editing}
                key={move.id} onClick={() => {
                  setOpening(move); setReplyId(undefined); setRecording(false); input.current?.focus();
                }}>{move.question}</button>)}
          </details>}
          {anchorId && !anchorInPage && <section className="chat-anchor" aria-label="Earlier message">
            <button className="interaction-button" onClick={toLatest}>Back to latest</button>
            {anchor.isPending ? <p role="status">Finding message…</p> : anchor.isError ? <p>Original message unavailable.</p>
              : anchor.data && <ol><ConversationMessage message={anchor.data} myId={myId} partner={name}
                onActions={showActions} onJump={jumpTo} /></ol>}
          </section>}
          <ol className="chat-messages">
            {items.map((message, index) => {
              const day = messageDate(message.created_at).toDateString();
              return <Fragment key={message.id}>
                {(index === 0 || day !== messageDate(items[index - 1].created_at).toDateString()) &&
                  <li className="chat-day">{messageDate(message.created_at).toLocaleDateString([], { dateStyle: "medium" })}</li>}
                <ConversationMessage message={message} myId={myId} partner={name} onActions={showActions} onJump={jumpTo}
                  status={message.sender_id === myId && (message.is_read || message.id === last?.id)
                    ? (message.is_read ? "Read" : "Sent") : undefined} />
              </Fragment>;
            })}
            {pendingItems.map((entry) => <MessageBubble key={entry.id} content={entry.content} mine
              status={entry.error ? `Failed: ${entry.error}` : "Sending…"} retry={entry.error && !pending ? () => void send(entry) : undefined} />)}
            {gamesAvailable && <li className="game-thread-slot"><GameShelf scope="match" conversationId={match.id} onSelect={setGames} /></li>}
          </ol>
        </>}
    </div>
    {jump && <button className="interaction-button chat-jump" onClick={toLatest}><ArrowDown size={16} aria-hidden="true" /> Latest</button>}
    {!unavailable && <div className="chat-bottom">
      {realtime.typing === match.id && <p className="chat-typing" role="status">{name.split(" ")[0]} is typing…</p>}
      <details className="chat-starters">
        <summary><Sparkles size={15} aria-hidden="true" /> {gamesAvailable ? "Conversation starters and games" : "Conversation starters"}</summary>
        <div>
          {suggestions.map((value) => <button key={value} type="button" disabled={!!draft.trim()}
            onClick={(event) => useSuggestion(value, event.currentTarget)}>{value}</button>)}
          {quickStarters.map(([label, value]) => <button key={label} type="button" disabled={!!draft.trim()}
            onClick={(event) => useSuggestion(value, event.currentTarget)}>{label}</button>)}
        </div>
        {(flags.music_chemistry || flags.date_planning) && <div className="experience-actions">
          {flags.music_chemistry && <Link className="interaction-button" to={"/music?match=" + match.id}>Music after class</Link>}
          {flags.date_planning && <Link className="interaction-button" to={"/date-experiences?match=" + match.id}>Date experiences</Link>}
        </div>}
      </details>
      {(opening || replyMessage || editing) && <div className="chat-draft-context">
        <span>{editing ? "Editing your message" : opening ? "Opening Move · " + opening.question
          : replyMessage ? "Replying to " + (replyMessage.sender_id === myId ? "yourself" : name) + " · " + quotedText(replyMessage) : ""}</span>
        <button className="interaction-button" onClick={() => {
          if (editing) { setDraft(editing.previous); setEditing(undefined); }
          setOpening(undefined); setReplyId(undefined); input.current?.focus();
        }}>Cancel</button>
      </div>}
      {actionError && !dialog && <p role="alert" className="campus-error">{actionError}</p>}
      {recording && <ChatVoiceRecorder thread={thread} replyId={replyMessage && !replyMessage.withdrawn ? replyMessage.id : undefined}
        onSent={() => { setRecording(false); setReplyId(undefined); toLatest(); void refresh(); }} />}
      <div className="chat-compose-row">
        {flags.music_chemistry && !editing && !opening && <button ref={musicTrigger} type="button" className="chat-icon"
          aria-label="Share music" onClick={() => setShareMusic(true)}><Music2 size={18} aria-hidden="true" /></button>}
        {!editing && !opening && <button type="button" className="chat-icon" aria-label={recording ? "Close voice recorder" : "Record voice message"}
          aria-expanded={recording} onClick={() => setRecording(!recording)}><Mic size={18} aria-hidden="true" /></button>}
        <ChatComposer draft={draft} onChange={updateDraft} pending={pending || actionBusy || recording} input={input} onSend={submit} />
      </div>
    </div>}
    {gamesAvailable && games && !unavailable && <GamesHub scope="match" conversationId={match.id} partner={name} partnerId={match.other_user.user_id}
      initialGame={typeof games === "string" ? games : undefined} onClose={() => setGames(undefined)}
      onChat={() => { setGames(undefined); window.requestAnimationFrame(() => input.current?.focus()); }} />}
    {flags.music_chemistry && shareMusic && !unavailable && <ShareMusicDialog match={match.id} onClose={() => {
      setShareMusic(false); window.requestAnimationFrame(() => musicTrigger.current?.focus());
    }} />}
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
    {dialog === "settings" && <InteractionDialog title="Conversation options" closeable={!actionBusy} onClose={closeDialog}>
      <div className="chat-action-options">
        <button className="interaction-button" onClick={() => setDialog("search")}>Search this conversation</button>
        <button className="interaction-button" disabled={actionBusy} onClick={() => void change("/settings", "PATCH", { muted: !match.muted }, closeDialog)}>
          {match.muted ? "Unmute conversation" : "Mute conversation"}</button>
        <button className="interaction-button" disabled={actionBusy} onClick={() => void change("/settings", "PATCH", { archived: !match.archived }, () => {
          closeDialog(); navigate("/chat");
        })}>{match.archived ? "Unarchive conversation" : "Archive conversation"}</button>
        <button className="interaction-button" disabled={actionBusy} onClick={() => void change("/settings", "PATCH", { marked_unread: true }, () => {
          closeDialog(); navigate("/chat");
        })}>Mark unread</button>
        <label>Conversation reminder <select value={match.reminder_hours ?? ""} disabled={actionBusy}
          onChange={(event) => void change("/settings", "PATCH", { reminder_hours: Number(event.target.value) || null })}>
          <option value="">Off</option><option value={24}>After 1 day</option><option value={48}>After 2 days</option>
          <option value={72}>After 3 days</option><option value={168}>After 1 week</option>
        </select></label>
        <Link to="/notifications">Global reminder preferences</Link>
        {match.reminder_hours && <button className="interaction-button" disabled={actionBusy}
          onClick={() => void change("/reminder", "DELETE", undefined, closeDialog)}>Dismiss current reminder</button>}
      </div>
      {actionError && <p role="alert">{actionError}</p>}
    </InteractionDialog>}
    {dialog === "search" && <ChatSearch matchId={match.id} onClose={closeDialog} onSelect={(_, id) => jumpTo(id)} />}
    {dialog === "actions" && <InteractionDialog title="Message actions" closeable={!actionBusy} onClose={closeDialog}>
      {!actionMessage ? <p>Message unavailable.</p> : <>
        {!actionMessage.withdrawn && <div className="chat-reaction-picker" role="group" aria-label="React to message">
          {Object.entries(reactions).map(([key, value]) => <button className="interaction-button" type="button" key={key}
            aria-label={value.name + " reaction"} aria-pressed={actionMessage.my_reaction === key} disabled={actionBusy}
            onClick={() => void change("/messages/" + actionMessage.id + "/reaction", "PUT",
              { emoji: actionMessage.my_reaction === key ? null : key as Reaction }, closeDialog)}>{value.emoji}</button>)}
        </div>}
        <div className="chat-action-options">
          {!actionMessage.withdrawn && <button className="interaction-button" onClick={() => {
            setReplyId(actionMessage.id); setOpening(undefined); setEditing(undefined); closeDialog();
            requestAnimationFrame(() => input.current?.focus());
          }}>Reply</button>}
          {actionMessage.can_edit && <button className="interaction-button" onClick={() => edit(actionMessage)}>Edit message</button>}
          <button className="interaction-button" onClick={() => confirmDelete(false)}>Delete for me</button>
          {actionMessage.can_withdraw && <button className="interaction-button" onClick={() => confirmDelete(true)}>Delete for everyone</button>}
          {!actionMessage.withdrawn && actionMessage.sender_id !== myId &&
            <button className="interaction-button" onClick={() => setDialog("report")}>
              {actionMessage.message_type === "voice" ? "Report voice message" : "Report message"}
            </button>}
        </div>
      </>}
      {actionError && <p role="alert">{actionError}</p>}
    </InteractionDialog>}
    {dialog === "delete" && <InteractionDialog title={deleteEveryone ? "Delete for everyone?" : "Delete for me?"}
      closeable={!actionBusy} onClose={closeDialog}>
      <p>{deleteEveryone ? "The message will be removed from both conversation views." : "Only your view will hide this message."}</p>
      {actionError && <p role="alert">{actionError}</p>}
      <div className="like-actions">
        <button className="interaction-button" disabled={actionBusy} onClick={closeDialog}>Cancel</button>
        <button className="interaction-button primary" disabled={actionBusy || !actionId}
          onClick={() => void change("/messages/" + actionId + (deleteEveryone ? "?everyone=true" : ""), "DELETE", undefined, closeDialog, actionId)}>Confirm delete</button>
      </div>
    </InteractionDialog>}
    {dialog === "report" && actionMessage && <SafetyModal targetUserId={match.other_user.user_id} targetName={name}
      reportTitle={actionMessage.message_type === "voice" ? "Report voice message" : "Report message"}
      reportPath={thread + "/messages/" + actionMessage.id + "/report"} onClose={closeDialog} />}
  </section>;
}
