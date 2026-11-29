import { useEffect, useRef, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Heart, LockKeyhole, Sparkles } from "lucide-react";
import { Link, useOutletContext } from "react-router-dom";
import { BrandMark } from "@/components/BrandMark";
import { ChatAvatar, ChatComposer, MessageBubble } from "@/components/chat/ChatElements";
import { InteractionDialog } from "@/components/InteractionDialog";
import type { RealtimeChat } from "@/hooks/useWebSocket";
import { apiFetch } from "@/lib/api";
import type { MatchUserPreview } from "@/types/api";
import "@/styles/blind-match.css";

const api = "/api/v1/blind-match";
type Session = {
  id: number;
  status: "active" | "revealed";
  my_alias: string;
  other_alias: string;
  my_reveal_consent: boolean;
  other_reveal_consent: boolean;
  compatibility_reasons: string[];
  shared_interests: string[];
  match_id: number | null;
  revealed_user: MatchUserPreview | null;
};
type Status = { opted_in: boolean; eligible: boolean; waiting: boolean; session: Session | null };
type Message = { id: number; is_mine: boolean; client_id: string | null; content: string; created_at: string };

function AliasPortrait({ partner = false }: { partner?: boolean }) {
  return <span className={`blind-portrait ${partner ? "partner" : ""}`} aria-hidden="true">
    {partner ? <Sparkles size={26} /> : <Heart size={26} />}
  </span>;
}

function AnonymousChat({ session, connection }: { session: Session; connection: RealtimeChat["connection"] }) {
  const client = useQueryClient();
  const panel = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const sending = useRef(false);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<{ id: string; content: string; error?: string }>();
  const [busy, setBusy] = useState(false);
  const query = useInfiniteQuery({
    queryKey: ["blind-match", "messages", session.id],
    queryFn: ({ pageParam }) => apiFetch<Message[]>(`${api}/${session.id}/messages${pageParam ? `?before_id=${pageParam}` : ""}`),
    initialPageParam: 0,
    getNextPageParam: (page) => page.length === 40 ? page[0].id : undefined,
    refetchInterval: connection === "connected" ? false : 4000,
  });
  const messages = query.data?.pages.slice().reverse().flat() ?? [];
  const newest = messages.at(-1)?.id;
  const unsaved = pending && !messages.some((message) => message.client_id === pending.id);
  const nearEnd = useRef(true);
  useEffect(() => {
    if (panel.current && nearEnd.current) panel.current.scrollTop = panel.current.scrollHeight;
  }, [newest, pending?.id]);

  async function send(entry: { id: string; content: string }) {
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    setPending({ id: entry.id, content: entry.content });
    nearEnd.current = true;
    try {
      await apiFetch(`${api}/${session.id}/messages`, {
        method: "POST", body: JSON.stringify({ content: entry.content, client_id: entry.id }),
      });
      await client.invalidateQueries({ queryKey: ["blind-match", "messages", session.id] });
      setPending(undefined);
    } catch (error) {
      setPending({ ...entry, error: error instanceof Error ? error.message : "Couldn't send." });
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  const starters = ["What's your favourite place on campus?", "What's currently on your playlist?"];
  if (session.shared_interests[0]) starters.unshift(`What got you into ${session.shared_interests[0]}?`);
  return <section className="blind-chat" aria-label="Anonymous conversation">
    <header><h2>Anonymous chat</h2>
      <p role="status">{connection === "connected" ? "Live updates connected" : "Reconnecting live updates"}</p>
    </header>
    <div className="blind-history" ref={panel} tabIndex={0} aria-label="Message history" onScroll={({ currentTarget }) => {
      nearEnd.current = currentTarget.scrollHeight - currentTarget.scrollTop - currentTarget.clientHeight < 64;
    }}>
      {query.isPending ? <p role="status">Loading messages…</p> : query.isError ?
        <p role="alert">Couldn't load messages. <button className="interaction-button" onClick={() => void query.refetch()}>Retry history</button></p> :
        <>
          {query.hasNextPage && <button className="interaction-button" disabled={query.isFetchingNextPage}
            onClick={() => void query.fetchNextPage()}>Load earlier messages</button>}
          {!messages.length && <p>Start with a question, or write your own.</p>}
          <ol className="chat-messages">
            {messages.map((message) => <MessageBubble key={message.id} mine={message.is_mine}
              time={message.created_at} content={message.content} />)}
            {unsaved && <MessageBubble mine content={pending.content} status={pending.error ? `Failed: ${pending.error}` : "Sending…"}
              retry={pending.error && !busy ? () => void send(pending) : undefined} />}
          </ol>
        </>}
    </div>
    <div className="blind-starters">
      {starters.map((value) => <button key={value} className="interaction-button" disabled={!!draft.trim()}
        onClick={() => { setDraft(value); input.current?.focus(); }}>{value}</button>)}
    </div>
    <ChatComposer input={input} draft={draft} onChange={setDraft} maxLength={1000} pending={busy || !!unsaved}
      onSend={() => {
        const content = draft.trim();
        if (!content) return;
        setDraft("");
        void send({ id: crypto.randomUUID(), content });
      }} />
    {unsaved && pending.error && <button className="interaction-button" onClick={() => {
      setPending(undefined);
      if (!draft) setDraft(pending.content);
    }}>Return failed message to draft</button>}
  </section>;
}

export function BlindMatchPage() {
  const client = useQueryClient();
  const { connection } = useOutletContext<RealtimeChat>();
  const [panel, setPanel] = useState<"leave" | "block" | "report" | "reveal" | "disable">();
  const [category, setCategory] = useState("harassment");
  const [details, setDetails] = useState("");
  const [feedback, setFeedback] = useState("");
  const query = useQuery({
    queryKey: ["blind-match", "status"], queryFn: () => apiFetch<Status>(`${api}/status`),
    refetchInterval: (state) => state.state.data?.waiting || state.state.data?.session?.status === "active" ? 5000 : false,
  });
  const status = query.data;
  const session = status?.session;
  useEffect(() => {
    if (session?.status !== "active") setPanel((current) => current === "disable" ? current : undefined);
  }, [session?.status, session?.id]);
  const mutation = useMutation({
    mutationFn: ({ path, method, body }: { path: string; method: string; body?: object; originPanel: typeof panel }) =>
      apiFetch(`${api}${path}`, { method, body: body ? JSON.stringify(body) : undefined }),
    onMutate: () => setFeedback(""),
    onSuccess: async (_response, { path, originPanel }) => {
      if (originPanel) setPanel((current) => current === originPanel ? undefined : current);
      if (path.endsWith("/report")) setFeedback("Report sent to campus moderation.");
      if (path.endsWith("/leave") || path.endsWith("/block")) setFeedback("Your anonymous conversation has ended.");
      for (const key of ["blind-match", "matches", "likes", "discovery", "me"]) {
        await client.invalidateQueries({ queryKey: [key] });
      }
    },
  });
  const act = (path: string, method = "POST", body?: object) => mutation.mutate({ path, method, body, originPanel: panel });
  function open(next: typeof panel) {
    if (!mutation.isPending) mutation.reset();
    setFeedback("");
    setPanel(next);
  }
  const error = mutation.error && <p className="blind-error" role="alert">{mutation.error.message}</p>;
  const title = panel === "leave" ? "End this conversation?"
    : panel === "block" ? "Block this partner?" : panel === "report" ? "Report this conversation"
    : panel === "disable" ? "Turn off Blind Match?" : "Reveal your identity?";
  const action = panel === "disable" ? "Turn off Blind Match" : panel === "leave" ? "Confirm end"
    : panel === "block" ? "Confirm block" : "Confirm reveal";
  const toggle = (enabled: boolean) => act("/preference", "PUT", { enabled });

  return <div className="blind-page">
    <Link className="blind-back" to="/discover"><ArrowLeft size={17} aria-hidden="true" /> Discovery</Link>
    <header className="blind-heading">
      <BrandMark />
      <h1>Blind Match</h1>
      <p>Meet someone through shared interests and personality. Choose together when to put a face to the chat.</p>
    </header>
    {feedback && <p className="blind-feedback" role="status">{feedback}</p>}
    {query.isPending && <p role="status" className="blind-panel">Loading Blind Match…</p>}
    {query.isError && <div className="blind-panel"><p role="alert">Couldn't load Blind Match.</p>
      <button className="interaction-button" onClick={() => void query.refetch()}>Try again</button></div>}
    {!panel && error}

    {status && !query.isError && (session?.status === "revealed" && session.revealed_user && session.match_id ?
      <section className="blind-panel blind-reveal" aria-live="polite">
        <ChatAvatar name={session.revealed_user.display_name} photo={session.revealed_user.photos[0]?.url} />
        <h2>Meet {session.revealed_user.display_name}</h2>
        <p>You both chose to reveal. Your messages are ready in Chats.</p>
        <Link className="interaction-button primary" to={`/chat/${session.match_id}`}>Continue conversation</Link>
        <button className="interaction-button" disabled={mutation.isPending || !status.eligible}
          onClick={() => act("/join")}>Find another Blind Match</button>
        {status.opted_in && <button className="interaction-button" onClick={() => open("disable")}>Opt out</button>}
      </section> : session?.status === "active" ?
      <div className="blind-active">
        <section className="blind-panel blind-card" aria-label="Anonymous compatibility">
          <div className="blind-aliases">
            <figure><AliasPortrait /><figcaption>You · {session.my_alias}</figcaption></figure>
            <figure><AliasPortrait partner /><figcaption>{session.other_alias}</figcaption></figure>
          </div>
          <h2>Why you matched</h2>
          <ul>{session.compatibility_reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
          {!!session.shared_interests.length && <div className="like-tags" aria-label="Shared interests">
            {session.shared_interests.map((interest) => <span key={interest}>{interest}</span>)}
          </div>}
          <p className="blind-privacy">Your name and photos stay private until you both choose to reveal. Share personal details only if you want to.</p>
          {session.my_reveal_consent ?
            <><p role="status">You chose to reveal. Your identity stays private while waiting for your partner.</p>
              <button className="interaction-button" disabled={mutation.isPending}
                onClick={() => act(`/${session.id}/reveal`, "DELETE")}>Withdraw reveal consent</button></> :
            <>{session.other_reveal_consent && <p role="status">Your partner is ready to reveal. The choice is yours.</p>}
              <button className="interaction-button primary" onClick={() => open("reveal")}>Reveal My Identity</button></>}
          <div className="blind-actions">
            <button className="interaction-button" onClick={() => open("leave")}>End chat</button>
            <button className="interaction-button" onClick={() => open("block")}>Block partner</button>
            <button className="interaction-button" onClick={() => open("report")}>Report</button>
          </div>
          <button className="interaction-button" onClick={() => open("disable")}>Opt out</button>
        </section>
        <AnonymousChat key={session.id} session={session} connection={connection} />
      </div> : <section className="blind-panel blind-ready">
        {status.waiting ? <>
          <span className="blind-wait-icon"><Sparkles size={25} aria-hidden="true" /></span>
          <h2>Looking for a partner</h2>
          <p role="status">You’re in the queue. You can leave this page and return. Your place expires after 15 minutes.</p>
          <button className="interaction-button" disabled={mutation.isPending}
            onClick={() => act("/queue", "DELETE")}>Stop looking</button>
        </> : <>
          <LockKeyhole size={26} aria-hidden="true" />
          <h2>{status.opted_in ? "Find someone new" : "Start with a conversation"}</h2>
          <p>Blind Match pairs students on your campus who are also looking now. Names and profile photos stay hidden until you both consent.</p>
          {status.opted_in ? <>
            <button className="interaction-button primary" disabled={mutation.isPending || !status.eligible}
              onClick={() => act("/join")}>{mutation.isPending ? "Finding a partner…" : "Find a Blind Match"}</button>
            {!status.eligible && <p>To join, resume Discovery and turn off Incognito in <Link to="/profile">Profile</Link>.</p>}
          </> : <button className="interaction-button primary" disabled={mutation.isPending} onClick={() => toggle(true)}>Opt in</button>}
        </>}
        {status.opted_in && <button className="interaction-button" onClick={() => open("disable")}>Opt out</button>}
      </section>)}

    {panel && <InteractionDialog title={title} onClose={() => setPanel(undefined)} closeable={!mutation.isPending}>
      {panel === "report" && session ? <form className="chat-report" onSubmit={(event) => {
        event.preventDefault();
        act(`/${session.id}/report`, "POST", { category, details: details.trim() });
      }}>
        <label>Category<select value={category} onChange={(event) => setCategory(event.target.value)}>
          <option value="harassment">Harassment or bullying</option>
          <option value="inappropriate_content">Inappropriate content</option>
          <option value="spam">Spam</option>
          <option value="underage">Suspected under-18 user</option>
          <option value="fake_profile">Impersonation</option>
          <option value="other">Other safety concern</option>
        </select></label>
        <label>What happened?<textarea required maxLength={1000} minLength={5} rows={3} value={details}
          onChange={(event) => setDetails(event.target.value)} /></label>
        <button className="interaction-button primary" disabled={mutation.isPending || details.trim().length < 5}>Submit report</button>
      </form> : <>
        <p>{panel === "reveal" ? "Your name and photos will appear only if your partner also consents. You can withdraw until then."
          : panel === "block" ? "This ends the chat and prevents this partner from contacting you again."
          : panel === "disable" ? "This removes you from the queue and ends any active anonymous chat."
          : "You’ll both lose access to this anonymous chat."}</p>
        <button className="interaction-button primary" disabled={mutation.isPending} onClick={() => {
          if (panel === "disable") toggle(false);
          else if (session) act(`/${session.id}/${panel}`);
        }}>{action}</button>
      </>}
      {error}
    </InteractionDialog>}
  </div>;
}
