import { useEffect, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, Heart, MapPin, MessageCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { BrandMark } from "@/components/BrandMark";
import { InteractionDialog } from "@/components/InteractionDialog";
import { SafetyModal } from "@/components/SafetyModal";
import { apiFetch } from "@/lib/api";
import { campusTime } from "@/lib/campusTime";
import type { MatchItem } from "@/types/api";
import "@/styles/campus-experiences.css";
import "@/styles/engagement.css";

const base = "/api/v1/discovery";
export function EngagementPage({ title, intro, children }: { title: string; intro?: string; children: ReactNode }) {
  return <div className="campus-feature engagement">
    <Link className="campus-back" to="/discover">← Discovery</Link>
    <header className="campus-heading"><BrandMark /><h1>{title}</h1>{intro && <p>{intro}</p>}</header>
    {children}
  </div>;
}

export function Retry({ label, run }: { label: string; run: () => void }) {
  return <div className="campus-state"><p role="alert">{label}</p>
    <button className="interaction-button" onClick={run}>Try again</button>
  </div>;
}

type Daily = {
  date: string; question: string; next_refresh_at: string;
  my_answer: { answer: string; shared?: boolean } | null;
  answers: { user_id: number; display_name: string; answer: string; match_id: number | null; liked: boolean; can_like: boolean }[];
};

function DailyForm({ daily, busy, save, remove }: {
  daily: Daily; busy: boolean; save: (answer: string, shared: boolean) => void; remove: () => void;
}) {
  return <form className="campus-form" onSubmit={(event) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    save(String(form.get("answer")).trim(), form.has("shared"));
  }}>
    <label>Your answer<textarea name="answer" rows={4} maxLength={240} minLength={2} required
      defaultValue={daily.my_answer?.answer} placeholder="What comes to mind?" /></label>
    <label className="engagement-check">
      <input type="checkbox" name="shared" defaultChecked={daily.my_answer?.shared ?? false} />
      Share with eligible students who can see my profile
    </label>
    <div className="engagement-actions">
      <button className="interaction-button primary" disabled={busy}>{daily.my_answer ? "Update answer" : "Save answer"}</button>
      {daily.my_answer && <button type="button" className="interaction-button" disabled={busy} onClick={remove}>Remove answer</button>}
    </div>
  </form>;
}

export function DailyQuestionPage() {
  const client = useQueryClient();
  const [status, feedback] = useState("");
  const [newMatch, setNewMatch] = useState<number>();
  const [safety, setSafety] = useState<Daily["answers"][number]>();
  const daily = useQuery({ queryKey: ["daily-question"], queryFn: () => apiFetch<Daily>(base + "/daily-question") });
  useEffect(() => {
    if (!daily.data?.next_refresh_at) return;
    const delay = Date.parse(daily.data.next_refresh_at) - Date.now();
    const timer = window.setTimeout(() => void client.invalidateQueries({ queryKey: ["daily-question"] }), Math.max(1000, delay));
    return () => window.clearTimeout(timer);
  }, [client, daily.data?.next_refresh_at]);
  const write = useMutation({
    mutationFn: async ({ method, answer, shared }: { method: string; answer?: string; shared?: boolean }) => {
      const date = daily.data!.date;
      await apiFetch(base + "/daily-question" + (method === "DELETE" ? "?question_date=" + date : ""), {
        method, body: method === "POST" ? JSON.stringify({ answer, shared, question_date: date }) : undefined,
      });
    },
    onSuccess: async (_, vars) => {
      await Promise.all(["daily-question", "discovery", "profile-preview", "weekly-pick"].map((key) => client.invalidateQueries({ queryKey: [key] })));
      feedback(vars.method === "DELETE" ? "Answer removed." : vars.shared ? "Answer shared." : "Private answer saved.");
    },
  });
  const like = useMutation({
    mutationFn: (id: number) => apiFetch<{ match_id: number | null }>(base + "/swipe", {
      method: "POST", body: JSON.stringify({
        target_user_id: id, action: "like", liked_item_type: "daily_answer", liked_item_ref: daily.data!.date,
      }),
    }),
    onSuccess: async (result) => {
      setNewMatch(result.match_id ?? undefined);
      feedback(result.match_id ? "You matched." : "Like sent.");
      await Promise.all(["daily-question", "likes", "matches", "discovery", "weekly-pick"].map((key) => client.invalidateQueries({ queryKey: [key] })));
    },
  });
  const data = daily.data;
  return <EngagementPage title="Daily Question" intro="A new conversation prompt every day. Answer for yourself or share it with campus.">
    {daily.isPending && <p className="campus-state" role="status">Loading today’s question…</p>}
    {daily.isError && <Retry label="Couldn’t load today’s question." run={() => void daily.refetch()} />}
    {data && <>
      <section className="engagement-feature">
        <p className="engagement-kicker"><CalendarDays size={17} aria-hidden="true" /> Next question {campusTime(data.next_refresh_at, true)}</p>
        <h2>{data.question}</h2>
        <DailyForm key={JSON.stringify([data.date, data.my_answer])} daily={data} busy={write.isPending}
          save={(answer, shared) => { feedback(""); write.mutate({ method: "POST", answer, shared }); }}
          remove={() => { feedback(""); write.mutate({ method: "DELETE" }); }} />
        {write.error && <p role="alert" className="campus-error">{write.error.message} <button onClick={() => void daily.refetch()}>Refresh question</button></p>}
      </section>
      {status && <p role="status" className="campus-state">{status} {newMatch && <Link to={"/chat/" + newMatch}>Open chat</Link>}</p>}
      {like.error && <p role="alert" className="campus-error">{like.error.message}</p>}
      <h2 className="engagement-section-title">Answers from campus</h2>
      {!data.answers.length && <p className="campus-state">No answers are visible to you yet. You can still write your own.</p>}
      <div className="engagement-grid">{data.answers.map((item) => <article className="engagement-card" key={item.user_id}>
        <h3>{item.display_name}</h3><p className="engagement-answer">{item.answer}</p>
        {item.match_id ? <Link className="interaction-button" to={"/chat/" + item.match_id}
          state={{ engagementDraft: "I saw your answer to the campus question. I'd love to hear more. " + data.question }}>
          <MessageCircle size={16} aria-hidden="true" /> Use as a conversation starter
        </Link> : item.liked ? <p>Answer liked</p> : item.can_like ? <button className="interaction-button" disabled={like.isPending}
          onClick={() => { feedback(""); setNewMatch(undefined); like.mutate(item.user_id); }}>
          <Heart size={16} aria-hidden="true" /> Like answer
        </button> : <Link className="interaction-button" to="/likes">Open Likes</Link>}
        <button className="interaction-button" onClick={() => setSafety(item)}>Report or block</button>
      </article>)}</div>
    </>}
    {safety && <SafetyModal targetUserId={safety.user_id} targetName={safety.display_name} onClose={() => setSafety(undefined)}
      onActionComplete={() => void client.invalidateQueries({ queryKey: ["daily-question"] })} />}
  </EngagementPage>;
}

export type DateIdea = { id: string; title: string; category: string; budget: string; spot: string; description: string; saved: boolean };
const categories: Record<string, string> = {
  coffee: "Coffee & food", study: "Study dates", music: "Music", explore: "Campus walks",
  sports: "Sports", creative: "Creative", casual: "Casual conversations",
};

function ShareIdea({ idea, close }: { idea: DateIdea; close: () => void }) {
  const matches = useQuery({ queryKey: ["matches"], queryFn: () => apiFetch<MatchItem[]>("/api/v1/matches") });
  return <InteractionDialog title="Share into a chat" onClose={close}>
    <p>Choose a conversation. The idea goes into your draft for you to review and send.</p>
    {matches.isPending && <p role="status">Loading conversations…</p>}
    {matches.isError && <Retry label="Couldn’t load conversations." run={() => void matches.refetch()} />}
    {matches.data?.length === 0 && <p>No conversations to share with yet.</p>}
    <ul className="engagement-share">{matches.data?.map(({ id, other_user }) => <li key={id}>
      <Link className="interaction-button" to={"/chat/" + id}
        state={{ engagementDraft: idea.title + " — " + idea.description + " Want to try it?" }}>{other_user.display_name}</Link>
    </li>)}</ul>
  </InteractionDialog>;
}

export function DateIdeasPage() {
  const client = useQueryClient();
  const [filter, setFilter] = useState("");
  const [free, setFree] = useState(false);
  const [showSaved, setShowSaved] = useState(false);
  const [sharing, share] = useState<DateIdea>();
  const [notice, setNotice] = useState("");
  const query = useQuery({ queryKey: ["date-ideas"], queryFn: () => apiFetch<DateIdea[]>(base + "/date-ideas") });
  const bookmark = useMutation({
    mutationFn: (idea: DateIdea) => apiFetch(base + "/date-ideas/" + idea.id + "/bookmark", {
      method: "PUT", body: JSON.stringify({ saved: !idea.saved }),
    }),
    onSuccess: async (_, idea) => {
      await client.invalidateQueries({ queryKey: ["date-ideas"] });
      setNotice(idea.saved ? "Bookmark removed." : "Idea bookmarked.");
    },
  });
  const rows = query.data?.filter((idea) => (!filter || idea.category === filter)
    && (!showSaved || idea.saved) && (!free || idea.budget.startsWith("Free")));
  return <EngagementPage title="Campus Date Ideas" intro="Low-pressure plans for two, with public campus meeting spots.">
    <div className="engagement-tools">
      <label>Category<select value={filter} onChange={(event) => setFilter(event.target.value)}>
        <option value="">All ideas</option>
        {Object.entries(categories).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
      <button className="interaction-button" aria-pressed={showSaved} onClick={() => setShowSaved(!showSaved)}>Bookmarked ideas</button>
      <button className="interaction-button" aria-pressed={free} onClick={() => setFree(!free)}>Free ideas</button>
    </div>
    {notice && <p role="status" className="campus-muted">{notice}</p>}
    {bookmark.error && <p role="alert" className="campus-error">{bookmark.error.message}</p>}
    {query.isPending && <p role="status" className="campus-state">Loading date ideas…</p>}
    {query.isError && <Retry label="Couldn’t load date ideas." run={() => void query.refetch()} />}
    {rows?.length === 0 && <p className="campus-state">{showSaved ? "No bookmarked ideas in this category." : "No date ideas in this category for your campus yet."}</p>}
    <div className="engagement-grid">{rows?.map((idea) => <article className="engagement-card" key={idea.id}>
      <p className="engagement-kicker">{categories[idea.category]} · {idea.budget}</p>
      <h2>{idea.title}</h2><p>{idea.description}</p>
      <p className="engagement-place"><MapPin size={17} aria-hidden="true" /> {idea.spot}</p>
      <div className="engagement-actions">
        <button className="interaction-button" aria-pressed={idea.saved} disabled={bookmark.isPending} onClick={() => bookmark.mutate(idea)}>
          {idea.saved ? "Remove bookmark" : "Bookmark"}
        </button>
        <button className="interaction-button" onClick={() => share(idea)}>Share in Chats</button>
        <Link className="interaction-button" to="/activities" state={{ idea }}>Plan a Hangout</Link>
      </div>
    </article>)}</div>
    {sharing && <ShareIdea idea={sharing} close={() => share(undefined)} />}
  </EngagementPage>;
}
