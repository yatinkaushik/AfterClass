import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { InteractionDialog } from "@/components/InteractionDialog";
import { SafetyModal } from "@/components/SafetyModal";
import { activityLabels, intentionLabels, studyLabels, timeLabel, QueryState, useHub, useHubAction, hub } from "@/components/campus/HubControls";
import { apiFetch } from "@/lib/api";

type Invitation = {
  id: string; kind: "availability" | "study" | "event"; topic: string; intention: "friendship" | "dating";
  status: "pending" | "accepted" | "declined" | "withdrawn" | "expired" | "ended";
  is_sender: boolean; intro: string; peer_id: number; peer_name: string; expires_at: string;
};
type Message = { id: number; mine: boolean; content: string; created_at: string };
type MessagePage = { items: Message[]; next_before: number | null };

function Conversation({ invitation, zone, onClose }: { invitation: Invitation; zone?: string; onClose: () => void }) {
  const [draft, setDraft] = useState("");
  const [older, setOlder] = useState<Message[]>([]);
  const [before, setBefore] = useState<number | null>();
  const retry = useRef<{ content: string; id: string } | undefined>(undefined);
  const path = `/conversations/${invitation.id}/messages`;
  const messages = useHub<MessagePage>(path);
  const history = useHub<MessagePage>(`${path}?before=${before ?? 1}`, !!before);
  const sending = useHubAction<Message>();
  const merged = [...new Map([...older, ...(history.data?.items ?? []), ...(messages.data?.items ?? [])]
    .map(message => [message.id, message])).values()].sort((a, b) => a.id - b.id);
  return <InteractionDialog title={`Campus conversation with ${invitation.peer_name}`} onClose={onClose} closeable={!sending.isPending}>
    <QueryState query={messages} label="activity messages" />
    {!messages.isError && messages.data && <>
      {(before ? history.data?.next_before : messages.data.next_before) && <button className="interaction-button"
        onClick={() => {
          setOlder(merged);
          setBefore((before ? history.data?.next_before : messages.data?.next_before) ?? null);
        }}>Older messages</button>}
      {before && <QueryState query={history} label="older messages" />}
      {merged.length ? <ol className="campus-hub-messages" aria-label="Conversation messages" aria-live="polite">
        {merged.map(message => <li key={message.id} className={message.mine ? "campus-hub-mine" : undefined}>
          <strong>{message.mine ? "You" : invitation.peer_name}</strong>
          <p>{message.content}</p><small>{timeLabel(message.created_at, zone)}</small>
        </li>)}
      </ol> : <p>Say hello or suggest a public campus meeting spot.</p>}
      <form className="campus-hub-form" onSubmit={event => {
        event.preventDefault();
        const content = draft.trim();
        if (!content) return;
        if (retry.current?.content !== content) retry.current = { content, id: crypto.randomUUID() };
        sending.mutate({ path, method: "POST", body: { content, client_id: retry.current.id } }, {
          onSuccess: () => { retry.current = undefined; setDraft(""); },
        });
      }}>
        <label>Message<textarea maxLength={1000} rows={2} value={draft} onChange={event => setDraft(event.target.value)} /></label>
        {sending.error && <p role="alert">{sending.error.message}</p>}
        <button className="interaction-button primary" disabled={!draft.trim() || sending.isPending}>Send message</button>
      </form>
    </>}
  </InteractionDialog>;
}

function RequestCard({ row, zone }: { row: Invitation; zone?: string }) {
  const action = useHubAction();
  const client = useQueryClient();
  const [conversation, setConversation] = useState(false);
  const [safety, setSafety] = useState(false);
  const send = (verb: string) => action.mutate({ path: `/requests/${row.id}/${verb}`, method: "POST" });
  const topic = row.kind === "availability" ? activityLabels[row.topic as keyof typeof activityLabels]
    : row.kind === "study" ? studyLabels[row.topic as keyof typeof studyLabels] : row.topic;
  return <article className="campus-hub-card">
    <div className="campus-hub-status"><span>{row.is_sender ? "Sent" : "Received"}</span><strong className="capitalize">{row.status}</strong></div>
    <h3>{row.peer_name}</h3>
    <p>{topic} · {row.kind === "study" ? "Academic study" : intentionLabels[row.intention]}</p>
    {row.intro && <p>{row.intro}</p>}
    {["pending", "accepted"].includes(row.status) && <p>Expires {timeLabel(row.expires_at, zone)}</p>}
    <div className="campus-hub-actions">
      {row.status === "pending" && (row.is_sender
        ? <button className="interaction-button" disabled={action.isPending} onClick={() => send("withdraw")}>Withdraw invitation</button>
        : <><button className="interaction-button primary" disabled={action.isPending} onClick={() => send("accept")}>Accept invitation</button>
          <button className="interaction-button" disabled={action.isPending} onClick={() => send("decline")}>Decline</button></>)}
      {row.status === "accepted" && <>
        <button className="interaction-button primary" onClick={() => setConversation(true)}>Open conversation</button>
        <button className="interaction-button" disabled={action.isPending} onClick={() => send("end")}>End connection</button>
      </>}
      <button className="interaction-button" onClick={() => setSafety(true)}>Safety</button>
    </div>
    {conversation && row.status === "accepted" && <Conversation invitation={row} zone={zone} onClose={() => setConversation(false)} />}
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
