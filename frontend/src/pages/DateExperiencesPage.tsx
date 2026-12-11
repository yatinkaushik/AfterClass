import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bookmark, CalendarHeart, Plus } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { ExperienceFrame, MatchPicker, useExperienceMatches } from "@/components/experiences/ExperienceFrame";
import { GamesHub } from "@/components/games/GamesHub";
import { useFeatures } from "@/lib/features";
import { InteractionDialog } from "@/components/InteractionDialog";
import { SafetyModal } from "@/components/SafetyModal";
import { apiFetch } from "@/lib/api";
import { experiences, scopePath, useExperienceAction, type Bucket, type Dates, type Idea, type Library } from "@/components/experiences/data";

function IdeaDetails({ idea }: { idea: Idea }) {
  return <>
    <h3>{idea.title}</h3><p>{idea.description}</p>
    <div className="experience-tags">{[idea.category, idea.budget, idea.minutes && "~" + idea.minutes + " minutes", idea.setting]
      .filter(Boolean).map(String).map(value => <span key={value}>{value}</span>)}</div>
    {idea.consideration && <p className="experience-muted">{idea.consideration}</p>}
  </>;
}

function BucketForm({ match, saved, close }: { match: number; saved?: Idea; close: () => void }) {
  const action = useExperienceAction();
  const [title, setTitle] = useState(saved?.title ?? "");
  const [description, setDescription] = useState(saved?.description ?? "");
  const attempt = useRef<{ key: string; id: string }>(null);
  return <InteractionDialog title={saved ? "Suggest this idea" : "Suggest an activity"} className="experience-dialog" onClose={close} closeable={!action.isPending}>
    <form className="experience-fields" onSubmit={event => {
      event.preventDefault();
      const fields = saved?.id ? { idea_id: saved.id } : { title, description };
      const key = JSON.stringify(fields);
      if (attempt.current?.key !== key) attempt.current = { key, id: crypto.randomUUID() };
      action.mutate({ path: scopePath(match) + "/bucket", method: "POST", body: { ...fields, client_id: attempt.current.id } },
        { onSuccess: close });
    }}>
      {saved ? <IdeaDetails idea={saved} /> : <>
        <label>Activity title<input required maxLength={80} value={title} onChange={event => setTitle(event.target.value)} /></label>
        <label>Description (optional)<textarea rows={3} maxLength={280} value={description}
          onChange={event => setDescription(event.target.value)} /></label>
      </>}
      <p className="experience-muted">Your match can review this idea in your shared bucket list.</p>
      {action.error && <p role="alert" className="experience-error">{action.error.message}</p>}
      <button className="interaction-button primary" disabled={action.isPending}>Add to bucket list</button>
    </form>
  </InteractionDialog>;
}

function BucketCard({ item, match, peer, partner, show }: {
  item: Bucket; match: number; peer: number; partner: string; show: (id: string) => void;
}) {
  const birth = scopePath(match) + "/bucket/" + item.id;
  const action = useExperienceAction<{ game_id: string }>();
  const [propose, setPropose] = useState(false);
  const [remove, setRemove] = useState(false);
  const [report, setReport] = useState(false);
  const [window, setWindow] = useState("");
  const attempt = useRef<{ window: string; id: string }>(null);
  return <article className="experience-card">
    <IdeaDetails idea={item.idea} />
    {item.state && <p className="experience-muted capitalize">{item.state}</p>}
    {item.both_interested && <p role="status">You both expressed interest.</p>}
    <div className="experience-actions">
      <button className="interaction-button" aria-pressed={item.interested} disabled={action.isPending}
        onClick={() => action.mutate({ path: birth + "/choice", method: "PUT", body: { interested: !item.interested } })}>Interested</button>
      <button className="interaction-button" aria-pressed={item.saved} disabled={action.isPending}
        onClick={() => action.mutate({ path: birth + "/choice", method: "PUT", body: { saved: !item.saved } })}>
        <Bookmark size={16} /> {item.saved ? "Saved for later" : "Save for later"}
      </button>
      {item.plan && item.state !== "cancelled" && item.plan.status !== "expired"
        ? <button className="interaction-button primary" onClick={() => show(item.plan!.id)}>Review plan</button>
        : <button className="interaction-button primary" onClick={() => setPropose(true)}>Propose a date plan</button>}
      {item.mine ? <button className="interaction-button" onClick={() => setRemove(true)}>Remove suggestion</button>
        : <button className="interaction-button" onClick={() => setReport(true)}>Report idea</button>}
    </div>
    {remove && <div className="experience-actions">
      <button className="interaction-button" onClick={() => setRemove(false)}>Keep idea</button>
      <button className="interaction-button" disabled={action.isPending} onClick={() =>
        action.mutate({ path: birth, method: "DELETE" })}>Confirm removal</button>
    </div>}
    {propose && <form className="experience-fields" onSubmit={event => {
      event.preventDefault();
      if (attempt.current?.window !== window) attempt.current = { window, id: crypto.randomUUID() };
      action.mutate({ path: birth + "/plan", method: "POST", body: { client_id: attempt.current.id, window: window || null } },
        { onSuccess: data => { setPropose(false); show(data.game_id); } });
    }}>
      <label>General time window<select value={window} onChange={event => setWindow(event.target.value)}>
        <option value="">Decide together</option><option>After class</option><option>Evening</option><option>Weekend</option>
      </select></label>
      <p className="experience-muted">Both participants must confirm the same proposal to agree to it.</p>
      <button className="interaction-button primary" disabled={action.isPending}>Send date proposal</button>
    </form>}
    {action.error && <p role="alert" className="experience-error">{action.error.message}</p>}
    {report && <SafetyModal targetUserId={peer} targetName={partner} reportPath={birth + "/report"}
      reportTitle="Report a date idea" onClose={() => setReport(false)} />}
  </article>;
}

export function DateExperiencesPage() {
  const flags = useFeatures();
  const [params, setParams] = useSearchParams();
  const match = Number(params.get("match")) || undefined;
  const matches = useExperienceMatches(match);
  const peer = matches.data?.find(row => row.id === match);
  const library = useQuery({ queryKey: ["experiences", "library"],
    queryFn: ({ signal }) => apiFetch<Library>(experiences + "/library", { signal }) });
  const save = useExperienceAction();
  const [selectedTab, setTab] = useState<"library" | "bucket" | "plans">(match ? "bucket" : "library");
  const tab = selectedTab === "bucket" && !flags.date_bucket_list ? "plans" : selectedTab;
  const [category, setCategory] = useState("");
  const [activity, setActivity] = useState("");
  const [budget, setBudget] = useState("");
  const [onlySaved, setOnlySaved] = useState(false);
  const [page, setPage] = useState(0);
  const [bucketPage, setBucketPage] = useState(0);
  const [olderPlans, setOlderPlans] = useState<number>();
  const [savedLater, setSavedLater] = useState(false);
  const [editor, setEditor] = useState<Idea | true>();
  const [room, setRoom] = useState<{ kind: "roulette" | "date"; id?: string }>();
  const data = useQuery({ queryKey: ["experiences", match, "dates", bucketPage, olderPlans], enabled: !!peer, retry: false, gcTime: 0,
    queryFn: ({ signal }) => apiFetch<Dates>(scopePath(match!) + "/dates?after=" + bucketPage + (olderPlans ? "&before_plan=" + olderPlans : ""), { signal }) });
  const ideas = library.data?.ideas ?? [];
  const visible = ideas.filter(idea => (!category || category === idea.category) && (!onlySaved || idea.saved) &&
    (!activity || activity === idea.activity) && (!budget || budget === idea.budget));
  return <ExperienceFrame title="Date experiences" intro="Find an idea for two and make a plan when you both want to." icon={<CalendarHeart size={29} />}>
    <div className="experience-actions">
      {flags.campus_date_ideas && <Link to="/date-ideas" className="interaction-button">Campus Date Ideas</Link>}
      {peer && <>
        {flags.date_roulette && <button className="interaction-button primary" onClick={() => setRoom({ kind: "roulette" })}>Open Date Roulette</button>}
        <button className="interaction-button" onClick={() => setRoom({ kind: "date" })}>Open Build a Date</button>
      </>}
    </div>
    <MatchPicker data={matches} match={match} setMatch={id => {
      setParams(id ? { match: String(id) } : {}, { replace: true }); setBucketPage(0); setOlderPlans(undefined);
      setTab(id ? "bucket" : "library");
    }} />
    <nav className="experience-tabs" aria-label="Date experiences">
      <button className="interaction-button" aria-pressed={tab === "library"} onClick={() => setTab("library")}>Idea library</button>
      {flags.date_bucket_list && <button className="interaction-button" disabled={!peer} aria-pressed={tab === "bucket"} onClick={() => setTab("bucket")}>Bucket list</button>}
      <button className="interaction-button" disabled={!peer} aria-pressed={tab === "plans"} onClick={() => setTab("plans")}>Date plans</button>
    </nav>
    {tab === "library" && <>
      <div className="experience-card experience-fields">
        <div className="experience-fields-pair">
          {([
            ["Category", category, setCategory, ideas.map(item => item.category)],
            ["Activity", activity, setActivity, ideas.map(item => item.activity)],
            ["Budget", budget, setBudget, ideas.map(item => item.budget)],
          ] as const).map(([label, value, apply, options]) => <label key={label}>{label}
            <select value={value} onChange={event => { apply(event.target.value); setPage(0); }}>
              <option value="">All</option>{[...new Set(options)].filter(Boolean).map(option => <option key={option}>{option}</option>)}
            </select>
          </label>)}
          <label className="experience-check"><input type="checkbox" checked={onlySaved}
            onChange={event => { setOnlySaved(event.target.checked); setPage(0); }} /> Bookmarked ideas</label>
        </div>
      </div>
      {library.isPending && <p role="status">Loading date ideas…</p>}
      {library.isError && <div><p role="alert">Couldn’t load the idea library.</p>
        <button className="interaction-button" onClick={() => void library.refetch()}>Retry idea library</button></div>}
      {library.isSuccess && !visible.length && <div><p role="status">No ideas match these filters.</p>
        <button className="interaction-button" onClick={() => {
          setActivity(""); setCategory(""); setBudget(""); setOnlySaved(false); setPage(0);
        }}>Clear idea filters</button></div>}
      {save.error && <p role="alert" className="experience-error">{save.error.message}</p>}
      <div className="experience-grid">{visible.slice(page * 12, (page + 1) * 12).map(idea => <article className="experience-card" key={idea.id}>
        <IdeaDetails idea={idea} />
        <div className="experience-actions">
          <button className="interaction-button" aria-pressed={!!idea.saved} disabled={save.isPending}
            onClick={() => save.mutate({ path: "/api/v1/discovery/date-ideas/" + idea.id + "/bookmark", method: "PUT", body: { saved: !idea.saved } })}>
            <Bookmark size={16} /> {idea.saved ? "Bookmarked" : "Bookmark"}
          </button>
          {peer && flags.date_bucket_list && <button className="interaction-button" onClick={() => setEditor(idea)}>Suggest to my match</button>}
        </div>
      </article>)}</div>
      <div className="experience-actions">
        {page > 0 && <button className="interaction-button" onClick={() => setPage(page - 1)}>Previous ideas</button>}
        {(page + 1) * 12 < visible.length && <button className="interaction-button" onClick={() => setPage(page + 1)}>More ideas</button>}
      </div>
    </>}
    {tab !== "library" && !peer && <p className="experience-muted">Choose an eligible match to open your shared plans.</p>}
    {tab !== "library" && peer && <>
      {data.isPending && <p role="status">Loading shared dates…</p>}
      {data.isError && <div><p role="alert">Couldn’t load shared dates.</p>
        <button className="interaction-button" onClick={() => void data.refetch()}>Retry shared dates</button></div>}
      {!data.isError && data.data && (tab === "bucket" ? <>
        <div className="experience-actions">
          <button className="interaction-button primary" onClick={() => setEditor(true)}><Plus size={17} /> Suggest an activity</button>
          <button className="interaction-button" aria-pressed={savedLater} onClick={() => setSavedLater(!savedLater)}>Saved for later</button>
        </div>
        <div className="experience-grid">{data.data.bucket.filter(item => !savedLater || item.saved).map(item => <BucketCard key={item.id}
          item={item} match={peer.id} peer={peer.other_user.user_id} partner={peer.other_user.display_name}
          show={id => setRoom({ kind: "roulette", id })} />)}</div>
        {data.data.bucket.length === 0 && <p className="experience-muted">Add a library idea or suggest something you’d like to try together.</p>}
        <div className="experience-actions">
          {bucketPage > 0 && <button className="interaction-button" onClick={() => setBucketPage(Math.max(0, bucketPage - 24))}>Newer suggestions</button>}
          {data.data.next_after !== null && <button className="interaction-button" onClick={() => setBucketPage(data.data!.next_after!)}>Earlier suggestions</button>}
        </div>
      </> : <>
        <div className="experience-grid">{data.data.plans.map(plan => <article key={plan.id} className="experience-card">
          <h3>{plan.title}</h3><p className="experience-muted capitalize">{plan.state}{plan.saved ? " · Saved" : ""}</p>
          <button className="interaction-button" onClick={() => setRoom({ kind: plan.kind === "date" ? "date" : "roulette", id: plan.id })}>Review date plan</button>
        </article>)}</div>
        {!data.data.plans.length && <p className="experience-muted">Start Date Roulette, Build a Date, or make a proposal from the bucket list.</p>}
        {olderPlans && <button className="interaction-button" onClick={() => setOlderPlans(undefined)}>Latest plans</button>}
        {data.data.next_plan && <button className="interaction-button" onClick={() => setOlderPlans(data.data?.next_plan ?? undefined)}>Earlier plans</button>}
      </>)}
    </>}
    {peer && flags.date_bucket_list && editor && <BucketForm match={peer.id} saved={typeof editor === "object" ? editor : undefined}
      close={() => { setEditor(undefined); setTab("bucket"); }} />}
    {peer && room && (room.kind === "date" || flags.date_roulette) && <GamesHub scope="match" conversationId={peer.id}
      onlyKind={room.kind} initialGame={room.id} partner={peer.other_user.display_name}
      partnerId={peer.other_user.user_id} onClose={() => setRoom(undefined)} />}
  </ExperienceFrame>;
}
