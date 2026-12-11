import { useRef, useState } from "react";
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { Gamepad2 } from "lucide-react";
import { InteractionDialog } from "@/components/InteractionDialog";
import { GameShelf, GamesHub } from "@/components/games/GamesHub";
import { SafetyModal } from "@/components/SafetyModal";
import { activityLabels, intentionLabels, studyLabels, timeLabel, QueryState, useHub, useHubAction, hub } from "@/components/campus/HubControls";
import { apiFetch } from "@/lib/api";
import { MomentContextLink } from "@/components/moments/MomentDisplay";
import { MusicCard, ShareMusicDialog } from "@/components/experiences/MusicControls";
import type { MusicAttachment } from "@/components/experiences/data";
import type { MomentContext } from "@/types/api";

type Invitation = {
  id: string; kind: "availability" | "study" | "event"; topic: string; intention: "friendship" | "dating";
  status: "pending" | "accepted" | "declined" | "withdrawn" | "expired" | "ended";
  is_sender: boolean; intro: string; peer_id: number; peer_name: string; expires_at: string;
};
type Message = { id: number; mine: boolean; content: string; created_at: string; moment_context?: MomentContext;
  music?: MusicAttachment | null };
type MessagePage = { items: Message[]; next_before: number | null };
const conversationTypes = { availability: "Free After Class", study: "Study Buddy", event: "Campus event connection" };

import { useFeatures } from "@/lib/features";

function Conversation({ invitation, zone, onClose }: { invitation: Invitation; zone?: string; onClose: () => void }) {
  const flags = useFeatures();
  const [draft, setDraft] = useState("");
  const [games, setGames] = useState<string | true>();
  const [shareMusic, setShareMusic] = useState(false);
  const retry = useRef<{ content: string; id: string } | undefined>(undefined);
  const input = useRef<HTMLTextAreaElement>(null);
  const path = `/conversations/${invitation.id}/messages`;
  const messages = useInfiniteQuery({ queryKey: ["campus-hub", path], initialPageParam: 0, staleTime: 0, refetchInterval: 5000,
    queryFn: ({ pageParam, signal }) => apiFetch<MessagePage>(hub + path + (pageParam ? "?before=" + pageParam : ""), { signal }),
    getNextPageParam: last => last.next_before ?? undefined });
  const sending = useHubAction<Message>();
  const merged = [...new Map((messages.data?.pages.flatMap(page => page.items) ?? [])
    .map(message => [message.id, message])).values()].sort((a, b) => a.id - b.id);
  const suggestions = invitation.kind === "study"
    ? ["What would you like to focus on first?", "Would reviewing one problem together be useful?"]
    : invitation.kind === "event" ? ["What part of the event are you looking forward to?", "Where should we meet at the public venue?"]
      : ["What would make this a good plan for you?", "Is there a public campus spot you like?"];
  return <InteractionDialog title={`Campus conversation with ${invitation.peer_name}`} onClose={onClose} closeable={!sending.isPending}>
    <p className="campus-muted">{conversationTypes[invitation.kind]}</p>
    <QueryState query={messages} label="activity messages" />
    {!messages.isError && messages.data && <>
      {messages.hasNextPage && <button className="interaction-button" disabled={messages.isFetchingNextPage}
        onClick={() => void messages.fetchNextPage()}>Older messages</button>}
      {merged.length ? <ol className="campus-hub-messages" aria-label="Conversation messages" aria-live="polite">
        {merged.map(message => <li key={message.id} className={message.mine ? "campus-hub-mine" : undefined}>
          <strong>{message.mine ? "You" : invitation.peer_name}</strong>
          {message.moment_context && <MomentContextLink context={message.moment_context} />}
          {message.music && <MusicCard music={message.music} />}
          {(!message.music || message.content !== "Shared music") && <p>{message.content}</p>}
          <small>{timeLabel(message.created_at, zone)}</small>
        </li>)}
      </ol> : <p>Say hello or suggest a public campus meeting spot.</p>}
      {flags.games && <GameShelf scope="campus" conversationId={invitation.id} onSelect={setGames} />}
      {flags.games && <button className="interaction-button game-campus-entry" onClick={() => setGames(true)}>
        <Gamepad2 size={18} aria-hidden="true" /> Conversation games
      </button>}
      {flags.music_chemistry && <button className="interaction-button" onClick={() => setShareMusic(true)}>Share a track</button>}
      <details>
        <summary>Conversation starters</summary>
        <div className="campus-hub-actions">{suggestions.map(suggestion =>
          <button className="interaction-button" key={suggestion} disabled={!!draft.trim()} onClick={() => {
            setDraft(suggestion); input.current?.focus();
          }}>{suggestion}</button>)}</div>
      </details>
      <form className="campus-hub-form" onSubmit={event => {
        event.preventDefault();
        const content = draft.trim();
        if (!content) return;
        if (retry.current?.content !== content) retry.current = { content, id: crypto.randomUUID() };
        sending.mutate({ path, method: "POST", body: { content, client_id: retry.current.id } }, {
          onSuccess: () => { retry.current = undefined; setDraft(""); },
        });
      }}>
        <label>Message<textarea ref={input} maxLength={1000} rows={2} value={draft} onChange={event => setDraft(event.target.value)} /></label>
        {sending.error && <p role="alert">{sending.error.message}</p>}
        <button className="interaction-button primary" disabled={!draft.trim() || sending.isPending}>Send message</button>
      </form>
    </>}
    {flags.games && games && !messages.isError && <GamesHub scope="campus" conversationId={invitation.id} partner={invitation.peer_name}
      partnerId={invitation.peer_id} initialGame={typeof games === "string" ? games : undefined}
      onClose={() => setGames(undefined)}
      onChat={() => { setGames(undefined); window.requestAnimationFrame(() => input.current?.focus()); }} />}
    {flags.music_chemistry && shareMusic && !messages.isError && <ShareMusicDialog campus={invitation.id} onClose={() => setShareMusic(false)} />}
  </InteractionDialog>;
}

function RequestCard({ row, zone }: { row: Invitation; zone?: string }) {
  const action = useHubAction();
  const client = useQueryClient();
  const [conversation, setConversation] = useState(false);
  const [safety, setSafety] = useState(false);
  const [ending, setEnding] = useState(false);
  const send = (verb: string) => action.mutate({ path: `/requests/${row.id}/${verb}`, method: "POST" });
  const topic = row.kind === "availability" ? activityLabels[row.topic as keyof typeof activityLabels]
    : row.kind === "study" ? studyLabels[row.topic as keyof typeof studyLabels] : row.topic;
  return <article className="campus-hub-card">
    <div className="campus-hub-status"><span>{row.is_sender ? "Sent" : "Received"}</span><strong className="capitalize">{row.status}</strong></div>
    <h3>{row.peer_name}</h3>
    <p>{conversationTypes[row.kind]} · {topic} · {row.kind === "study" ? "Academic study" : intentionLabels[row.intention]}</p>
    {row.intro && <p>{row.intro}</p>}
    {["pending", "accepted"].includes(row.status) && <p>Expires {timeLabel(row.expires_at, zone)}</p>}
    <div className="campus-hub-actions">
      {row.status === "pending" && (row.is_sender
        ? <button className="interaction-button" disabled={action.isPending} onClick={() => send("withdraw")}>Withdraw invitation</button>
        : <><button className="interaction-button primary" disabled={action.isPending} onClick={() => send("accept")}>Accept invitation</button>
          <button className="interaction-button" disabled={action.isPending} onClick={() => send("decline")}>Decline</button></>)}
      {row.status === "accepted" && <>
        <button className="interaction-button primary" onClick={() => setConversation(true)}>Open conversation</button>
        <button className="interaction-button" disabled={action.isPending} onClick={() => setEnding(true)}>End connection</button>
      </>}
      <button className="interaction-button" onClick={() => setSafety(true)}>Safety</button>
    </div>
    {conversation && row.status === "accepted" && <Conversation invitation={row} zone={zone} onClose={() => setConversation(false)} />}
    {ending && <InteractionDialog title="End activity connection?" closeable={!action.isPending} onClose={() => setEnding(false)}>
      <p>This closes the activity conversation for both participants.</p>
      {action.error && <p role="alert">{action.error.message}</p>}
      <div className="campus-hub-actions">
        <button className="interaction-button" disabled={action.isPending} onClick={() => setEnding(false)}>Cancel</button>
        <button className="interaction-button primary" disabled={action.isPending} onClick={() =>
          action.mutate({ path: `/requests/${row.id}/end`, method: "POST" }, {
            onSuccess: () => { setEnding(false); setConversation(false); },
          })}>Confirm end connection</button>
      </div>
    </InteractionDialog>}
    {safety && <SafetyModal targetUserId={row.peer_id} targetName={row.peer_name} reportPath={`${hub}/reports/${row.id}`}
      onClose={() => setSafety(false)} onActionComplete={() => void client.invalidateQueries({ queryKey: ["campus-hub"] })} />}
  </article>;
}

export function CampusRequests({ zone }: { zone?: string }) {
  const requests = useHub<Invitation[]>("/requests");
  return <section className="campus-hub-stream">
    <div className="campus-hub-card">
      <h2>Campus invitations</h2>
      <p>Accept an invitation to open an activity conversation. You can end the connection at any time.</p>
    </div>
    <QueryState query={requests} label="campus invitations" />
    {requests.data?.length === 0 && <p className="campus-hub-card">Sent and received campus invitations will appear here.</p>}
    <div className="campus-hub-grid">
      {requests.data?.map(row => <RequestCard key={row.id} row={row} zone={zone} />)}
    </div>
  </section>;
}
