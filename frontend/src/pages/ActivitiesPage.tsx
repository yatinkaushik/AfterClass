import { useLocation } from "react-router-dom";
import type { DateIdea } from "@/pages/EngagementPages";
import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, Coffee, Dumbbell, Gamepad2, GraduationCap, MapPin, MessageCircle, Music2, Palette, Plus, Sparkles, Users, Utensils } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { ChatAvatar } from "@/components/chat/ChatElements";
import { InteractionDialog } from "@/components/InteractionDialog";
import { apiFetch } from "@/lib/api";
import { campusDateInput, campusTime } from "@/lib/campusTime";
import type { ActivityItem, Profile } from "@/types/api";
import "@/styles/campus-experiences.css";

const categories = [
  { id: "coffee", label: "Coffee", icon: Coffee },
  { id: "food", label: "Food", icon: Utensils },
  { id: "study", label: "Study sessions", icon: GraduationCap },
  { id: "music", label: "Music & jamming", icon: Music2 },
  { id: "sports", label: "Sports & fitness", icon: Dumbbell },
  { id: "gaming", label: "Gaming", icon: Gamepad2 },
  { id: "events", label: "Campus events", icon: CalendarDays },
  { id: "creative", label: "Creative activities", icon: Palette },
  { id: "casual", label: "Casual conversations", icon: MessageCircle },
  { id: "explore", label: "Exploring", icon: MapPin },
  { id: "other", label: "Other activities", icon: Sparkles },
];
const views = [
  ["upcoming", "Upcoming", "No upcoming hangouts"],
  ["hosted", "Hosting", "You haven’t hosted a hangout yet"],
  ["joined", "Joined", "You haven’t joined a hangout yet"],
] as const;
type View = typeof views[number][0];
type Panel = { kind: "create" } | { kind: "edit" | "cancel" | "report"; item: ActivityItem };
type Action = { path: string; method: string; body?: object; success?: string; created?: boolean };

function HangoutCard({ item, busy, onPanel, onAction }: {
  item: ActivityItem; busy: boolean; onPanel: (panel: Panel) => void; onAction: (action: Action) => void;
}) {
  const category = categories.find(({ id }) => id === item.category);
  const Icon = category?.icon ?? Sparkles;
  const active = item.status === "open" || item.status === "full";
  const spotsLeft = Math.max(0, item.max_participants - item.participant_count);
  return <article className="hangout-card">
    <div className="hangout-top">
      <span className="hangout-icon"><Icon size={24} aria-hidden="true" /></span>
      <p>{category?.label ?? "Campus activity"}</p>
    </div>
    <h2>{item.title}</h2>
    <p className="hangout-description">{item.description}</p>
    <dl className="hangout-facts">
      <div><dt><CalendarDays size={16} aria-hidden="true" /><span className="sr-only">When</span></dt>
        <dd><time dateTime={item.scheduled_for}>{campusTime(item.scheduled_for, true)}</time></dd></div>
      <div><dt><MapPin size={16} aria-hidden="true" /><span className="sr-only">Location</span></dt><dd>{item.spot}</dd></div>
      <div><dt><Users size={16} aria-hidden="true" /><span className="sr-only">Availability</span></dt>
        <dd>{item.participant_count} / {item.max_participants} people
          <span>{active ? (spotsLeft === 0 ? "Full" : `${spotsLeft} ${spotsLeft === 1 ? "spot" : "spots"} left`) :
            item.status === "cancelled" ? "Cancelled" : "Completed"}</span></dd></div>
    </dl>
    <footer className="hangout-footer">
      <div className="hangout-host">
        <ChatAvatar name={item.creator.display_name} photo={item.creator.photos[0]?.thumb_url} />
        <p>{item.is_host ? "You’re hosting" : <>Hosted by <strong>{item.creator.display_name}</strong></>}</p>
      </div>
      {!!item.participants.length && <details className="hangout-group">
        <summary>View group</summary>
        <ul>{item.participants.map((person) => <li key={person.user_id}>{person.display_name}</li>)}</ul>
      </details>}
      <div className="hangout-actions">
        {item.is_host ? active && <>
          <button className="interaction-button" disabled={busy} onClick={() => onPanel({ kind: "edit", item })}>Edit</button>
          <button className="interaction-button" disabled={busy} onClick={() => onPanel({ kind: "cancel", item })}>Cancel hangout</button>
        </> : <>
          {active && (item.is_joined || item.status !== "full") &&
            <button className={`interaction-button ${item.is_joined ? "" : "primary"}`} disabled={busy}
              onClick={() => onAction(item.is_joined
                ? { path: `/${item.id}/leave`, method: "POST", success: "You left the hangout." }
                : { path: `/${item.id}/join`, method: "POST", body: {}, success: "You joined the hangout." })}>
              {item.is_joined ? "Leave hangout" : "Join hangout"}
            </button>}
          <button className="interaction-button" disabled={busy} onClick={() => onPanel({ kind: "report", item })}>Report</button>
        </>}
      </div>
    </footer>
  </article>;
}

function HangoutForm({ item, idea, locations, pending, onSubmit }: {
  item?: ActivityItem; idea?: DateIdea; locations: string[]; pending: boolean; onSubmit: (form: FormData) => void;
}) {
  const when = item ? new Date(item.scheduled_for) : new Date(Date.now() + 3 * 3_600_000);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit(new FormData(event.currentTarget));
  }
  return <form className="campus-form" onSubmit={submit}>
    <label>Title<input name="title" required minLength={4} maxLength={120} defaultValue={item?.title ?? idea?.title} placeholder="Coffee after class" /></label>
    <label>What’s the plan?<textarea name="description" required minLength={8} maxLength={600} rows={3} defaultValue={item?.description ?? idea?.description} /></label>
    <div className="campus-fields">
      <label>Category<select name="category" defaultValue={item?.category ?? idea?.category ?? "coffee"}>
        {categories.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
      </select></label>
      <label>Public meeting spot<select name="spot" required defaultValue={locations.find((spot) => spot === (item?.spot ?? idea?.spot)) ?? locations[0]}>
        {locations.map((spot) => <option key={spot}>{spot}</option>)}
      </select></label>
    </div>
    <div className="campus-fields campus-schedule">
      <label>Date and time (IST)<input name="scheduled_for" type="datetime-local" required
        min={campusDateInput(new Date())} defaultValue={campusDateInput(when)} /></label>
      <label>Capacity, including you<input name="max_participants" type="number" required min={2} max={20}
        defaultValue={item?.max_participants ?? 4} /></label>
    </div>
    <p className="campus-muted">Meet in an open campus space. Keep contact details and residential addresses out of the plan.</p>
    <button className="interaction-button primary" disabled={pending || !locations.length}>{item ? "Save changes" : "Post hangout"}</button>
  </form>;
}

export function ActivitiesPage() {
  const idea = (useLocation().state as { idea?: DateIdea } | null)?.idea;
  const client = useQueryClient();
  const lock = useRef(false);
  const [view, setView] = useState<View>("upcoming");
  const [category, setCategory] = useState("");
  const [panel, setPanel] = useState<Panel | undefined>(idea ? { kind: "create" } : undefined);
  const [feedback, setFeedback] = useState("");
  const [formError, setFormError] = useState("");
  const { data: me } = useQuery({ queryKey: ["me"], queryFn: () => apiFetch<Profile>("/api/v1/profile/me") });
  const query = useQuery({
    queryKey: ["activities", view, category],
    queryFn: () => apiFetch<ActivityItem[]>(`/api/v1/activities?view=${view}${category ? `&category=${category}` : ""}`),
    refetchInterval: 30_000,
  });
  const mutation = useMutation({
    mutationFn: ({ path, method, body }: Action) =>
      apiFetch(`/api/v1/activities${path}`, { method, body: body ? JSON.stringify(body) : undefined }),
    onSuccess: async (_, action) => {
      setPanel(undefined);
      setFeedback(action.success ?? "");
      if (action.created) { setCategory(""); setView("hosted"); }
      await client.invalidateQueries({ queryKey: ["activities"] });
    },
    onError: async () => { await client.invalidateQueries({ queryKey: ["activities"] }); },
    onSettled: () => { lock.current = false; },
  });

  function act(action: Action) {
    if (lock.current) return;
    lock.current = true;
    setFeedback("");
    setFormError("");
    mutation.mutate(action);
  }
  function open(next: Panel) {
    mutation.reset();
    setFeedback("");
    setFormError("");
    setPanel(next);
  }
  function save(form: FormData, item?: ActivityItem) {
    const date = new Date(`${form.get("scheduled_for")}+05:30`);
    if (!Number.isFinite(date.getTime())) { setFormError("Choose a valid date and time."); return; }
    act({
      path: item ? `/${item.id}` : "", method: item ? "PUT" : "POST",
      body: { ...Object.fromEntries(form.entries()), scheduled_for: date.toISOString(), max_participants: Number(form.get("max_participants")) },
      created: !item, success: item ? "Hangout updated." : "Hangout posted.",
    });
  }
  const activeView = views.find(([id]) => id === view)!;
  const rows = [...(query.data ?? [])].sort((a, b) => {
    const archived = (item: ActivityItem) => Number(item.status === "cancelled" || item.status === "completed");
    return archived(a) - archived(b) || (archived(a) ? -1 : 1) * (Date.parse(a.scheduled_for) - Date.parse(b.scheduled_for));
  });
  const error = formError || mutation.error?.message;
  return <div className="campus-feature">
    <header className="campus-heading">
      <BrandMark />
      <h1>Campus Hangouts</h1>
      <p>Find company for coffee, a study break, or something you’ve been meaning to try.</p>
      <button className="interaction-button primary" disabled={!me?.campus.spots_json.length || mutation.isPending}
        onClick={() => open({ kind: "create" })}><Plus size={18} aria-hidden="true" /> Host a hangout</button>
    </header>
    <div className="hangout-controls">
      <nav className="hangout-views" aria-label="Hangout views">
        {views.map(([id, label]) => <button key={id} className="interaction-button" aria-pressed={view === id}
          onClick={() => { mutation.reset(); setFeedback(""); setView(id); }}>{label}</button>)}
      </nav>
      <label className="campus-category">Category<select value={category} onChange={(event) => setCategory(event.target.value)}>
        <option value="">All categories</option>
        {categories.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
      </select></label>
    </div>
    {feedback && <p className="campus-feedback" role="status">{feedback}</p>}
    {error && !panel && <p className="campus-error" role="alert">{error}</p>}
    {query.isPending ? <p role="status" className="campus-state">Loading hangouts…</p>
      : query.isError ? <div className="campus-state">
        <p role="alert">Couldn’t load hangouts.</p>
        <button className="interaction-button" onClick={() => void query.refetch()}>Try again</button>
      </div> : !rows.length ? <div className="campus-state">
        <h2>{category ? "No hangouts in this category" : activeView[2]}</h2>
        <p>{category ? "Try another category." : view === "joined" ? "Find a plan that works for you in Upcoming." : "Start a plan in a public spot on campus."}</p>
        {category ? <button className="interaction-button" onClick={() => setCategory("")}>Clear category</button>
          : view === "joined" && <button className="interaction-button" onClick={() => setView("upcoming")}>Browse upcoming</button>}
      </div> : <div className="hangout-grid">
        {rows.map((item) => <HangoutCard key={item.id} item={item} busy={mutation.isPending} onPanel={open} onAction={act} />)}
      </div>}
    {panel && <InteractionDialog title={panel.kind === "create" ? "Host a hangout" : panel.kind === "edit" ? "Edit hangout"
      : panel.kind === "report" ? "Report hangout" : "Cancel this hangout?"}
      onClose={() => setPanel(undefined)} closeable={!mutation.isPending}>
      {panel.kind === "create" || panel.kind === "edit" ? <HangoutForm
        idea={panel.kind === "create" ? idea : undefined}
        item={panel.kind === "edit" ? panel.item : undefined} locations={me?.campus.spots_json ?? []}
        pending={mutation.isPending} onSubmit={(form) => save(form, panel.kind === "edit" ? panel.item : undefined)} />
        : panel.kind === "report" ? <form className="campus-form" onSubmit={(event) => {
          event.preventDefault();
          act({ path: `/${panel.item.id}/report`, method: "POST", body: Object.fromEntries(new FormData(event.currentTarget)),
            success: "Report sent to campus moderation." });
        }}>
          <label>Reason<select name="category">
            <option value="inappropriate_content">Unsafe plans or location</option>
            <option value="harassment">Harassment</option>
            <option value="spam">Spam</option>
            <option value="other">Other concern</option>
          </select></label>
          <label>What happened?<textarea name="details" required minLength={5} maxLength={1000} rows={3} /></label>
          <button className="interaction-button primary" disabled={mutation.isPending}>Submit report</button>
        </form> : <>
          <p>“{panel.item.title}” will appear as cancelled for people who joined.</p>
          <button className="interaction-button primary" disabled={mutation.isPending} onClick={() =>
            act({ path: `/${panel.item.id}`, method: "DELETE", success: "Hangout cancelled." })}>Confirm cancellation</button>
        </>}
      {error && <p className="campus-error" role="alert">{error}</p>}
    </InteractionDialog>}
  </div>;
}
