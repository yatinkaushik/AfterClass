import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CalendarHeart, Ellipsis, Mic, Search, Sparkles } from "lucide-react";
import { ChatComposer, MessageBubble } from "@/components/chat/ChatElements";
import { ChatVoiceRecorder } from "@/components/chat/ChatVoiceRecorder";
import { reactions } from "@/components/chat/ConversationMessage";
import { InteractionDialog } from "@/components/InteractionDialog";
import { SafetyModal } from "@/components/SafetyModal";
import { VoicePlayback } from "@/components/ProfileVoice";
import { apiFetch } from "@/lib/api";
import { useFeatures } from "@/lib/features";
import { GroupActivities, PlanPreview, type ActivityTab } from "./GroupActivities";
import { ActionError, Confirm, People } from "./PairProfiles";
import { groupName, keys, path, useDoubleDateAction, type Activities, type Group, type Message, type Person } from "./data";
import "@/styles/chat.css";

type Page = { messages: Message[]; next: number | null };
type SafetyTarget = { person: Person; message?: number };

function Bubble({ row, sender, actions, jump }: {
  row: Message; sender: string; actions: () => void; jump: (id: number) => void;
}) {
  return <MessageBubble mine={row.mine} time={row.created_at} status={row.edited ? "Edited" : undefined}
    actions={!row.deleted && <button type="button" className="dd-message-menu" aria-label="Message actions" onClick={actions}>
      <Ellipsis size={18} aria-hidden="true" /></button>}>
    <section id={`dd-message-${row.id}`} tabIndex={-1} className="dd-message-body">
      <strong className="dd-message-name">{row.mine ? "You" : sender}</strong>
      {row.reply && <button className="chat-quote dd-quote" type="button" disabled={!row.reply.available}
        onClick={() => jump(row.reply!.id)}>
        {row.reply.available ? <><strong>{row.reply.name}</strong><span>{row.reply.text}</span></> : "Original message unavailable"}
      </button>}
      {row.deleted ? <p className="dd-muted">Message removed</p> : row.kind === "voice"
        ? row.voice_url ? <VoicePlayback url={row.voice_url} title="Voice message" chat /> : <p>Voice message unavailable</p>
        : <p className="dd-preline">{row.content}</p>}
      {!!row.reactions.length && <ul className="dd-reactions">{row.reactions.map(reaction =>
        <li aria-label={`${reactions[reaction.emoji].name} ${reaction.count}${reaction.mine ? ", including you" : ""}`}
          key={reaction.emoji}><span aria-hidden="true">{reactions[reaction.emoji].emoji} {reaction.count}</span></li>)}</ul>}
    </section>
  </MessageBubble>;
}

export function GroupChat({ group, me, onBack }: { group: Group; me: number; onBack: () => void }) {
  const flags = useFeatures();
  const base = `/groups/${group.id}`;
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const [replyId, setReplyId] = useState<number>();
  const [editId, setEditId] = useState<number>();
  const [menuId, setMenuId] = useState<number>();
  const [deleteMessage, setDeleteMessage] = useState<{ id: number; everyone: boolean }>();
  const [tools, setTools] = useState<ActivityTab>();
  const [shared, setShared] = useState<string>();
  const [safety, setSafety] = useState<SafetyTarget>();
  const [options, setOptions] = useState(false);
  const [leave, setLeave] = useState(false);
  const [recording, setRecording] = useState(false);
  const [search, setSearch] = useState(false);
  const [query, setQuery] = useState("");
  const [draftQuery, setDraftQuery] = useState("");
  const [anchorId, setAnchorId] = useState<number>();
  const input = useRef<HTMLTextAreaElement>(null);
  const scroll = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const lastRead = useRef(group.read_through);
  const follow = useRef(true);
  const sendKey = useRef<{ fingerprint: string; uuid: string } | undefined>(undefined);
  const height = useRef<{ value: number; scroll: number } | undefined>(undefined);
  const action = useDoubleDateAction();
  const history = useInfiniteQuery({
    queryKey: [...keys, group.id, "history"],
    queryFn: ({ signal, pageParam }) => apiFetch<Page>(path + base + "/messages" + (pageParam ? `?before=${pageParam}` : ""), { signal }),
    initialPageParam: 0,
    getNextPageParam: page => page.next ?? undefined,
    gcTime: 0, retry: false,
  });
  const activities = useQuery({
    queryKey: [...keys, group.id, "activities"], queryFn: ({ signal }) => apiFetch<Activities>(path + base + "/activities", { signal }),
    gcTime: 0, retry: false,
  });
  const found = useInfiniteQuery({
    queryKey: [...keys, group.id, "search", query],
    queryFn: ({ signal, pageParam }) => apiFetch<Page>(path + base + `/messages?q=${encodeURIComponent(query)}&before=${pageParam}`, { signal }),
    initialPageParam: Number.MAX_SAFE_INTEGER,
    getNextPageParam: page => page.next ?? undefined,
    enabled: search && !!query,
    gcTime: 0, retry: false,
  });
  const anchor = useQuery({
    queryKey: [...keys, group.id, "message", anchorId],
    queryFn: ({ signal }) => apiFetch<Message>(path + base + "/messages/" + anchorId, { signal }),
    enabled: anchorId !== undefined,
    gcTime: 0, retry: false,
  });
  const list = history.data?.pages.slice().reverse().flatMap(page => page.messages) ?? [];
  const latest = list.at(-1)?.id;
  const menu = list.find(row => row.id === menuId) ?? (anchor.data?.id === menuId ? anchor.data : undefined);
  const reply = list.find(row => row.id === replyId) ?? (anchor.data?.id === replyId ? anchor.data : undefined);
  const plan = activities.data?.saved.find(row => row.id === shared);
  const roster = (uid: number) => group.participants.find((person) => person.id === uid);
  const title = groupName(group, me);

  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, []);
  useEffect(() => {
    const viewport = window.visualViewport;
    const update = () => {
      document.documentElement.style.setProperty("--dd-view-height", (viewport?.height ?? innerHeight) + "px");
      document.documentElement.style.setProperty("--dd-view-top", (viewport?.offsetTop ?? 0) + "px");
    };
    update();
    viewport?.addEventListener("resize", update);
    viewport?.addEventListener("scroll", update);
    return () => {
      viewport?.removeEventListener("resize", update);
      viewport?.removeEventListener("scroll", update);
      document.documentElement.style.removeProperty("--dd-view-height");
      document.documentElement.style.removeProperty("--dd-view-top");
    };
  }, []);
  useLayoutEffect(() => {
    const element = scroll.current;
    if (element && height.current && !history.isFetchingNextPage) {
      element.scrollTop = height.current.scroll + element.scrollHeight - height.current.value;
      height.current = undefined;
    } else if (element && follow.current) {
      element.scrollTop = element.scrollHeight;
    }
  }, [latest, list.length, history.isFetchingNextPage, activities.data?.saved.length]);
  useEffect(() => {
    if (!latest || latest <= lastRead.current || history.isError) return;
    lastRead.current = latest;
    void apiFetch(path + base + "/read", { method: "POST", body: JSON.stringify({ id: latest }) })
      .catch(() => { lastRead.current = group.read_through; });
  }, [latest, history.isError, group.read_through, base]);

  function submit() {
    const content = text.trim();
    if (!content || action.isPending) return;
    const fingerprint = JSON.stringify([content, reply?.id]);
    if (sendKey.current?.fingerprint !== fingerprint) sendKey.current = { fingerprint, uuid: crypto.randomUUID() };
    action.mutate(editId ? { at: base + "/messages/" + editId, method: "PATCH", body: { content } } : {
      at: base + "/messages", body: { content, client_id: sendKey.current.uuid, reply_to_id: reply?.id },
    }, { onSuccess: () => { setText(""); setReplyId(undefined); setEditId(undefined); sendKey.current = undefined; follow.current = true; } });
  }

  function jump(id: number) {
    const element = document.getElementById(`dd-message-${id}`);
    if (!element) { setAnchorId(id); return; }
    element.scrollIntoView({ block: "center" });
    (element as HTMLElement).focus({ preventScroll: true });
  }

  function replyTo(row: Message) {
    if (row.deleted) return;
    setMenuId(undefined);
    setEditId(undefined);
    setReplyId(row.id);
    requestAnimationFrame(() => input.current?.focus());
  }

  return <section className="dd-room" aria-label="Double Date conversation">
    <header className="dd-room-header">
      <button className="interaction-icon" aria-label="Back to groups" onClick={onBack}><ArrowLeft size={19} aria-hidden="true" /></button>
      <div className="dd-room-title"><h2 ref={heading} tabIndex={-1}>Double Date with {title}</h2>
        <p>{group.muted ? "Muted · " : ""}{group.archived ? "Archived · " : ""}Private group of four</p></div>
      <button className="interaction-icon" aria-label="Search group messages" onClick={() => setSearch(true)}><Search size={19} aria-hidden="true" /></button>
      <button className="interaction-icon" aria-label="Group options" onClick={() => setOptions(true)}><Ellipsis size={20} aria-hidden="true" /></button>
    </header>
    <div className="dd-roster"><People people={group.participants} group={group.id} /></div>
    <div className="dd-history" aria-label="Group messages" ref={scroll} tabIndex={0}
      onScroll={e => {
        const value = e.currentTarget;
        follow.current = value.scrollHeight - value.scrollTop - value.clientHeight < 72;
      }}>
      {history.isPending && <p role="status">Loading group messages…</p>}
      {history.isError && <><p role="alert">This group or its messages are unavailable.</p>
        <button className="interaction-button" onClick={() => void history.refetch()}>Try again</button></>}
      {!history.isPending && !history.isError && <>
        {history.hasNextPage && <button className="interaction-button" disabled={history.isFetchingNextPage}
          onClick={() => {
            if (scroll.current) height.current = { value: scroll.current.scrollHeight, scroll: scroll.current.scrollTop };
            void history.fetchNextPage();
          }}>Earlier messages</button>}
        {!list.length && <p className="dd-note">You all agreed to open this chat. Say hello or try an icebreaker when you’re ready.</p>}
        <ol className="chat-messages" aria-live="polite">{list.map(row =>
          <Bubble key={row.id} row={row} sender={roster(row.sender)?.name ?? "Group member"}
            actions={() => setMenuId(row.id)} jump={jump} />)}</ol>
        {flags.date_planning && activities.isSuccess && activities.data.saved.filter(item => item.shared_at).map(item =>
          <button className="dd-shared-plan" key={item.id} onClick={() => setShared(item.id)}>
            <CalendarHeart size={20} aria-hidden="true" /><span><strong>Shared group date plan</strong>
              <small>{item.proposal?.categories.activity?.suggestion}</small></span>
          </button>)}
      </>}
    </div>
    <div className="dd-compose">
      <div className="dd-actions">
        <button className="interaction-button" onClick={() => setTools("starters")} disabled={!activities.isSuccess}>
          <Sparkles size={16} aria-hidden="true" /> Icebreakers
        </button>
        {flags.games && <button className="interaction-button" onClick={() => setTools("vibe")} disabled={!activities.isSuccess}>Vibe Check</button>}
        {flags.date_planning && <button className="interaction-button" onClick={() => setTools("plans")} disabled={!activities.isSuccess}>Date plans</button>}
      </div>
      {activities.isError && <button className="interaction-button" onClick={() => void activities.refetch()}>Retry group activities</button>}
      {(replyId || editId) && <div className="dd-note dd-reply-banner">
        <span>{editId ? "Editing your message" : "Replying to " + (reply ? roster(reply.sender)?.name : "an earlier message")}</span>
        <button className="interaction-button" onClick={() => { setReplyId(undefined); if (editId) setText(""); setEditId(undefined); }}>Cancel</button>
      </div>}
      {recording && <ChatVoiceRecorder thread={path + base} replyId={reply?.id} onSent={() => {
        setRecording(false); setReplyId(undefined); follow.current = true;
        void queryClient.invalidateQueries({ queryKey: keys });
      }} />}
      <ActionError error={action.error} />
      <div className="dd-compose-line">
        {!editId && <button className="interaction-icon" aria-expanded={recording} onClick={() => setRecording(!recording)}
          aria-label={recording ? "Close voice recorder" : "Record group voice message"}><Mic size={18} aria-hidden="true" /></button>}
        <ChatComposer draft={text} onChange={setText} onSend={submit} pending={action.isPending || history.isError || recording} input={input} />
      </div>
    </div>
    {tools && activities.isSuccess && <GroupActivities group={group} data={activities.data} base={base} initial={tools}
      onClose={() => setTools(undefined)} useStarter={starter => {
        setText(starter); setEditId(undefined); setTools(undefined); requestAnimationFrame(() => input.current?.focus());
      }} />}
    {flags.date_planning && plan && activities.isSuccess && <InteractionDialog title="Shared date plan" onClose={() => setShared(undefined)} className="dd-dialog">
      <PlanPreview plan={plan} />
    </InteractionDialog>}
    {search && <InteractionDialog title="Search group messages" onClose={() => setSearch(false)} className="dd-dialog">
      <form className="dd-form dd-actions" onSubmit={e => { e.preventDefault(); setQuery(draftQuery.trim()); }}>
        <input type="search" aria-label="Group message search" value={draftQuery} maxLength={80} onChange={e => setDraftQuery(e.target.value)} />
        <button className="interaction-button primary" disabled={!draftQuery.trim()}>Search</button>
      </form>
      {query && found.isPending && <p role="status">Searching…</p>}
      {found.isError && <p role="alert">Search is unavailable.</p>}
      {found.isSuccess && <div className="dd-stack">
        {found.data.pages.flatMap(page => page.messages).map(row => <button key={row.id} className="dd-starter" onClick={() => {
          setSearch(false);
          setAnchorId(row.id);
        }}><strong>{roster(row.sender)?.name}</strong> {row.content}</button>)}
        {!found.data.pages[0]?.messages.length && <p>No visible messages match that search.</p>}
        {found.hasNextPage && <button className="interaction-button" onClick={() => void found.fetchNextPage()}>Earlier results</button>}
      </div>}
    </InteractionDialog>}
    {anchorId && <InteractionDialog title="Earlier message" onClose={() => { setAnchorId(undefined); setMenuId(undefined); }}>
      {anchor.isPending && <p role="status">Finding message…</p>}
      {anchor.isError ? <p>Message unavailable.</p> : anchor.data && <ol>
        <Bubble row={anchor.data} sender={roster(anchor.data.sender)?.name ?? "Group member"} actions={() => setMenuId(anchor.data.id)} jump={jump} />
      </ol>}
    </InteractionDialog>}
    {menu && !menu.deleted && <InteractionDialog title="Message actions" onClose={() => setMenuId(undefined)}>
      <div className="dd-actions">{(Object.keys(reactions) as (keyof typeof reactions)[]).map(emoji => <button type="button"
        className="interaction-icon" aria-label={reactions[emoji].name + " reaction"}
        aria-pressed={!!menu.reactions.find(value => value.emoji === emoji && value.mine)} key={emoji} disabled={action.isPending}
        onClick={() => action.mutate({ at: base + "/messages/" + menu.id + "/reaction", method: "PUT",
          body: { emoji: menu.reactions.some(value => value.emoji === emoji && value.mine) ? null : emoji } },
          { onSuccess: () => setMenuId(undefined) })}><span aria-hidden="true">{reactions[emoji].emoji}</span></button>)}</div>
      <div className="dd-actions">
        <button className="interaction-button" onClick={() => replyTo(menu)}>Reply</button>
        {menu.mine && menu.kind === "text" && <button className="interaction-button" onClick={() => {
          setEditId(menu.id); setText(menu.content); setMenuId(undefined); setReplyId(undefined); setRecording(false);
          requestAnimationFrame(() => input.current?.focus());
        }}>Edit message</button>}
        <button className="interaction-button" onClick={() => { setDeleteMessage({ id: menu.id, everyone: false }); setMenuId(undefined); }}>Delete for me</button>
        {menu.mine && <button className="interaction-button" onClick={() => {
          setDeleteMessage({ id: menu.id, everyone: true }); setMenuId(undefined);
        }}>Delete for everyone</button>}
        {!menu.mine && roster(menu.sender) && <button className="interaction-button" onClick={() => {
          setSafety({ person: roster(menu.sender)!, message: menu.id }); setMenuId(undefined);
        }}>Report message</button>}
      </div>
    </InteractionDialog>}
    {deleteMessage && <Confirm title={deleteMessage.everyone ? "Remove this message for everyone?" : "Hide this message from your view?"}
      onClose={() => setDeleteMessage(undefined)} busy={action.isPending}
      run={() => action.mutate({ at: base + "/messages/" + deleteMessage.id + (deleteMessage.everyone ? "?everyone=true" : ""), method: "DELETE" },
        { onSuccess: () => { setDeleteMessage(undefined); setAnchorId(undefined); } })}>
      <ActionError error={action.error} />
    </Confirm>}
    {options && <InteractionDialog title="Group options" onClose={() => setOptions(false)}>
      <div className="dd-actions">
        <button className="interaction-button" onClick={() => action.mutate({ at: base + "/preferences", method: "PATCH", body: { muted: !group.muted } })}>
          {group.muted ? "Unmute group" : "Mute group"}</button>
        <button className="interaction-button" onClick={() => action.mutate({ at: base + "/preferences", method: "PATCH", body: { archived: !group.archived } })}>
          {group.archived ? "Unarchive group" : "Archive group"}</button>
        <button className="interaction-button" onClick={() => setLeave(true)}>Leave group</button>
      </div>
      <p>Report or block a participant</p>
      <div className="dd-actions">{group.participants.filter(person => person.id !== me).map(person =>
        <button className="interaction-button" key={person.id} onClick={() => setSafety({ person })}>{person.name}</button>)}</div>
      <ActionError error={action.error} />
    </InteractionDialog>}
    {leave && <Confirm title="Leave this Double Date group?" onClose={() => setLeave(false)} busy={action.isPending}
      run={() => action.mutate({ at: base, method: "DELETE" }, { onSuccess: onBack })}>
      <p>This closes the group and removes its conversations and plans for everyone.</p><ActionError error={action.error} />
    </Confirm>}
    {safety && <SafetyModal targetUserId={safety.person.id} targetName={safety.person.name}
      reportTitle={safety.message ? "Report group message" : undefined}
      reportPath={path + base + (safety.message ? `/messages/${safety.message}/report` : "/report")}
      onClose={() => setSafety(undefined)} onActionComplete={kind => {
        if (kind === "block") { void queryClient.resetQueries({ queryKey: keys }); onBack(); }
      }} />}
  </section>;
}
