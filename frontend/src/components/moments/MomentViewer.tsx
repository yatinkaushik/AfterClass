import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Bookmark, Flag, Heart, MessageCircle, Sparkles } from "lucide-react";
import { InteractionDialog } from "@/components/InteractionDialog";
import { SafetyModal } from "@/components/SafetyModal";
import { ApiError, apiFetch } from "@/lib/api";
import { useVisibleDeadline } from "@/hooks/useVisibleDeadline";
import { AudienceEditor } from "./MomentComposer";
import { MomentContent, MomentMeta } from "./MomentDisplay";
import { audiences, momentReactions, momentsPath, type MomentItem, type MomentReaction } from "./types";

type Action = { suffix: string; method: string; body?: object };

function pollLabel(row: MomentItem) {
  if (row.results) return row.results.total + " votes";
  if (row.minimum_votes) return "Results appear after at least " + row.minimum_votes + " eligible votes.";
  return "Vote to see results once enough people have joined in.";
}

function starter(row: MomentItem) {
  if (row.content.track) return "What do you like most about this track?";
  if (row.content.activity) return "How did you get into " + row.content.activity.toLowerCase() + "?";
  return row.kind === "photo" ? "What’s the story behind this photo?" : "What made you think of this?";
}

export function MomentViewer({ id, onClose, previous, next }: {
  id: string; onClose: () => void; previous?: () => void; next?: () => void;
}) {
  const client = useQueryClient();
  const url = momentsPath + "/" + id;
  const key = ["moments", "item", id];
  const result = useQuery({ queryKey: key, queryFn: ({ signal }) => apiFetch<MomentItem>(url, { signal }), retry: false });
  const current = result.data;
  const now = useVisibleDeadline([current?.expires_at], () => void client.resetQueries({ queryKey: ["moments"] }));
  const row = current && Date.parse(current.expires_at) > now && !result.isError ? current : undefined;
  const [panel, setPanel] = useState<"reply" | "like">();
  const [report, setReport] = useState(false);
  const [editAudience, setEditAudience] = useState(false);
  const [confirm, setConfirm] = useState<"delete" | "hide" | "mute">();
  const [text, setText] = useState("");
  const [success, setSuccess] = useState("");
  const [sent, setSent] = useState(false);
  const [confirmedLike, setConfirmedLike] = useState(false);
  const sendId = useRef<{ text: string; id: string }>(null);
  const seenId = useRef<string>(null);
  const touch = useRef<{ x: number; y: number }>(null);

  const action = useMutation({
    mutationFn: ({ suffix, method, body }: Action) =>
      apiFetch(url + suffix, { method, body: body ? JSON.stringify(body) : undefined }),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["moments"] }),
    onError: failure => {
      if (failure instanceof ApiError && failure.status === 404) void client.resetQueries({ queryKey: ["moments"] });
    },
  });
  const vote = useMutation({
    mutationFn: (position: number) => apiFetch<MomentItem>(url + "/vote", { method: "PUT", body: JSON.stringify({ position }) }),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["moments"] }),
    onError: failure => {
      if (failure instanceof ApiError && failure.status === 404) void client.resetQueries({ queryKey: ["moments"] });
    },
  });
  const send = useMutation({
    mutationFn: async () => {
      if (!row) return;
      if (panel === "like") {
        await apiFetch("/api/v1/discovery/swipe", {
          method: "POST", body: JSON.stringify({ target_user_id: row.author.id, action: "like",
            note: text.trim() || undefined, liked_item_type: "moment", liked_item_ref: id, confirm_moment_interest: confirmedLike }),
        });
        return;
      }
      if (!row.reply) return;
      const content = text.trim();
      if (sendId.current?.text !== content) sendId.current = { text: content, id: crypto.randomUUID() };
      const path = row.reply.kind === "match" ? "/api/v1/matches/" + row.reply.id : "/api/v1/campus-hub/conversations/" + row.reply.id;
      await apiFetch(path + "/messages", { method: "POST",
        body: JSON.stringify({ content, client_id: sendId.current.id, moment_id: id }) });
    },
    onSuccess: () => {
      setSent(true); setSuccess(panel === "like" ? "Like sent. You can see it in Likes." : "Reply sent to your conversation.");
      setPanel(undefined); setText("");
      for (const query of ["likes", "messages", "campus-hub", "matches"]) void client.invalidateQueries({ queryKey: [query] });
    },
    onError: failure => {
      if (failure instanceof ApiError && failure.status === 404) void client.resetQueries({ queryKey: ["moments"] });
    },
  });

  useEffect(() => {
    if (!row || row.seen || row.mine || seenId.current === id) return;
    seenId.current = id;
    void apiFetch(url + "/state", { method: "PATCH", body: JSON.stringify({ seen: true }) })
      .then(() => {
        // Keep the open detail stable while the Unseen tab refreshes behind it.
        client.setQueryData<MomentItem>(["moments", "item", id], latest => latest ? { ...latest, seen: true } : latest);
        void client.invalidateQueries({ queryKey: ["moments", "feed"] });
      }).catch(() => { seenId.current = null; });
  }, [row, url, client, id]);

  function retire() {
    if (!confirm) return;
    const request = confirm === "delete" ? { suffix: "", method: "DELETE" } : confirm === "mute"
      ? { suffix: "/mute", method: "POST" } : { suffix: "/state", method: "PATCH", body: { hidden: true } };
    action.mutate(request, { onSuccess: () => { void client.resetQueries({ queryKey: ["moments"] }); onClose(); } });
  }

  return <InteractionDialog title="Campus Moment" onClose={onClose} closeable={!send.isPending} className="mom-dialog mom-viewer">
    <nav className="mom-view-nav" aria-label="Moment navigation">
      <button type="button" className="interaction-button" disabled={!previous} onClick={previous}><ArrowLeft size={16} /> Previous</button>
      <button type="button" className="interaction-button" disabled={!next} onClick={next}>Next <ArrowRight size={16} /></button>
    </nav>
    {result.isPending && <p role="status">Opening Moment…</p>}
    {!row && !result.isPending && <div className="mom-state">
      <Sparkles size={25} aria-hidden="true" />
      <h3>Moment unavailable</h3>
      {result.error && !(result.error instanceof ApiError && result.error.status === 404)
        ? <button className="interaction-button" type="button" onClick={() => void result.refetch()}>Retry loading</button>
        : <p>It may have expired or its audience may have changed.</p>}
    </div>}
    {row && <>
      <section className="mom-view-body" aria-label="Moment content"
        onPointerDown={event => {
          if (event.pointerType === "touch" && !(event.target as HTMLElement).closest("button, a, input")) {
            touch.current = { x: event.clientX, y: event.clientY };
          }
        }}
        onPointerUp={event => {
          const point = touch.current;
          touch.current = null;
          if (!point) return;
          const x = event.clientX - point.x, y = event.clientY - point.y;
          if (Math.abs(x) > 66 && Math.abs(x) > 2 * Math.abs(y)) (x < 0 ? next : previous)?.();
        }} onPointerCancel={() => { touch.current = null; }}>
        <MomentMeta moment={row} />
        <MomentContent kind={row.kind} text={row.text} content={row.content} photo={row.photo} detailed />
        <p className="mom-subtle"><time dateTime={row.expires_at}>
          Available until {new Date(row.expires_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}
        </time> · {audiences[row.audience].label}</p>
      </section>
      {row.kind === "poll" && <fieldset className="mom-poll">
        <legend>Poll options</legend>
        {row.options.map(option => <div className="mom-poll-option" key={option.position}>
          {row.mine ? <strong>{option.label}</strong> : <button type="button" className="interaction-button"
            disabled={vote.isPending} aria-pressed={row.my_vote === option.position}
            onClick={() => vote.mutate(option.position)}>{option.label}</button>}
          {row.results && <div className="mom-poll-result">
            <progress aria-label={option.label + " votes"} max={row.results.total} value={row.results.counts[option.position] ?? 0} />
            <span>{row.results.counts[option.position] ?? 0}</span>
          </div>}
        </div>)}
        <p className="mom-subtle" aria-live="polite">{pollLabel(row)}</p>
        {vote.error && <p role="alert" className="mom-error">{vote.error.message}</p>}
      </fieldset>}
      {row.mine && row.private_reactions && row.private_reactions.length > 0 && <section>
        <h3>Private reactions</h3>
        <ul className="mom-private">{row.private_reactions.map((entry, i) => <li key={i}>{entry.name} · {momentReactions[entry.value].label}</li>)}</ul>
      </section>}
      {row.reply && <div className="mom-reactions" role="group" aria-label="Private reactions">
        {(Object.entries(momentReactions) as [MomentReaction, { emoji: string; label: string }][]).map(([value, reaction]) =>
          <button key={value} type="button" className="interaction-button" title={reaction.label}
            aria-label={reaction.label + " reaction"} aria-pressed={row.my_reaction === value} disabled={action.isPending}
            onClick={() => action.mutate({ suffix: "/reaction", method: "PUT", body: { value: row.my_reaction === value ? null : value } })}>
            {reaction.emoji}
          </button>)}
      </div>}
      <div className="mom-view-actions">
        {row.mine ? <>
          <button type="button" className="interaction-button" onClick={() => setEditAudience(true)}>Change audience</button>
          <button type="button" className="interaction-button" onClick={() => setConfirm("delete")}>Delete Moment</button>
        </> : <>
          {!sent && row.reply && <button type="button" className="interaction-button primary" onClick={() => setPanel(panel === "reply" ? undefined : "reply")}>
            <MessageCircle size={16} aria-hidden="true" /> Reply
          </button>}
          {!sent && row.can_like && <button type="button" className="interaction-button primary" onClick={() => setPanel(panel === "like" ? undefined : "like")}>
            <Heart size={16} aria-hidden="true" /> Like Moment
          </button>}
          <button type="button" className="interaction-button" aria-pressed={row.saved} disabled={action.isPending}
            onClick={() => action.mutate({ suffix: "/state", method: "PATCH", body: { saved: !row.saved } })}>
            <Bookmark size={16} aria-hidden="true" /> {row.saved ? "Saved" : "Save"}
          </button>
          <button type="button" className="interaction-button" onClick={() => setReport(true)}><Flag size={15} aria-hidden="true" /> Report</button>
          <button type="button" className="interaction-button" onClick={() => setConfirm("hide")}>Hide</button>
          <button type="button" className="interaction-button" onClick={() => setConfirm("mute")}>Mute author</button>
        </>}
      </div>
      {action.error && <p role="alert" className="mom-error">{action.error.message}</p>}
      {confirm && <div className="mom-confirm">
        <p>{confirm === "delete" ? "Delete this Moment and remove any saved access?"
          : confirm === "mute" ? "Hide this author’s Moments? You can unmute them in Audience settings."
            : "Hide this Moment from your feed and bookmarks?"}</p>
        <div className="mom-view-actions">
          <button type="button" className="interaction-button" onClick={() => setConfirm(undefined)}>Keep Moment</button>
          <button type="button" className="interaction-button primary" disabled={action.isPending} onClick={retire}>
            {confirm === "delete" ? "Confirm deletion" : confirm === "mute" ? "Confirm mute" : "Confirm hide"}
          </button>
        </div>
      </div>}
      {panel && <form className="mom-form mom-confirm" onSubmit={event => { event.preventDefault(); send.mutate(); }}>
        <p>{panel === "reply" ? "Your reply goes to your existing conversation." : "A like goes to Likes. The usual mutual match is still required before chatting."}</p>
        <label>{panel === "reply" ? "Reply" : "Comment (optional)"}
          <textarea rows={3} maxLength={280} required={panel === "reply"} value={text}
            onChange={event => setText(event.target.value)} />
        </label>
        {panel === "reply" && !text && <button type="button" className="mom-link" onClick={() => setText(starter(row))}>Use a conversation starter</button>}
        {panel === "like" && <label className="mom-check"><input required type="checkbox" checked={confirmedLike}
          onChange={event => setConfirmedLike(event.target.checked)} /> Send my name and like to this author</label>}
        {send.error && <p role="alert" className="mom-error">{send.error.message}</p>}
        <button type="submit" className="interaction-button primary" disabled={send.isPending || (panel === "like" ? !confirmedLike : !text.trim())}>
          {send.isPending ? "Sending…" : panel === "like" ? "Send like" : "Send reply"}
        </button>
      </form>}
      {success && <p role="status">{success} {sent && row.reply && <Link className="mom-link"
        to={row.reply.kind === "match" ? "/chat/" + row.reply.id : "/campus?view=requests"}>Open conversation</Link>}</p>}
      {report && <SafetyModal targetUserId={row.author.id} targetName={row.author.name}
        reportPath={url + "/report"} reportTitle="Report Moment" moment
        onClose={() => setReport(false)} onActionComplete={() => { void client.resetQueries({ queryKey: ["moments"] }); onClose(); }} />}
      {editAudience && <AudienceEditor moment={row} onClose={() => setEditAudience(false)} onSave={() => {
        setEditAudience(false); void client.resetQueries({ queryKey: ["moments"] });
      }} />}
    </>}
  </InteractionDialog>;
}
