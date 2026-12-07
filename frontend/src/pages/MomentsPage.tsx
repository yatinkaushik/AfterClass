import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Bookmark, Plus, Settings2, Sparkles } from "lucide-react";
import { InteractionDialog } from "@/components/InteractionDialog";
import { MomentComposer } from "@/components/moments/MomentComposer";
import { MomentCard, momentKinds } from "@/components/moments/MomentDisplay";
import { MomentViewer } from "@/components/moments/MomentViewer";
import { audiences, momentsPath, type MomentItem, type Own, type Page, type Settings } from "@/components/moments/types";
import { useVisibleDeadline } from "@/hooks/useVisibleDeadline";
import { apiFetch } from "@/lib/api";
import type { Profile } from "@/types/api";

const tabs = { recent: "Recent", unseen: "Unseen", saved: "Saved", mine: "My Moments" };
type Tab = keyof typeof tabs;

function MomentSettings({ settings, onClose }: { settings: Settings; onClose: () => void }) {
  const client = useQueryClient();
  const mutes = useQuery({ queryKey: ["moments", "mutes"],
    queryFn: ({ signal }) => apiFetch<{ id: number; name: string }[]>(momentsPath + "/mutes", { signal }) });
  const update = useMutation({
    mutationFn: (body: Partial<Pick<Settings, "enabled" | "archive" | "poll_updates">>) =>
      apiFetch<Settings>(momentsPath + "/settings", { method: "PATCH", body: JSON.stringify(body) }),
    onSuccess: value => {
      client.setQueryData(["moments", "settings"], value);
      void client.invalidateQueries({ queryKey: ["moments"] });
    },
  });
  const unmute = useMutation({
    mutationFn: (id: number) => apiFetch(momentsPath + "/mutes/" + id, { method: "DELETE" }),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["moments"] }),
  });
  return <InteractionDialog title="Audience settings" onClose={onClose} className="mom-dialog">
    <p>New drafts start with romantic matches as their audience. You can change the audience on each Moment.</p>
    <label className="mom-check"><input type="checkbox" checked={settings.enabled} disabled={update.isPending}
      onChange={event => update.mutate({ enabled: event.target.checked })} />
      <span><strong>Participate in Campus Moments</strong><small>Turning this off hides your Moments and pauses your feed.</small></span>
    </label>
    <label className="mom-check"><input type="checkbox" checked={settings.archive} disabled={update.isPending}
      onChange={event => update.mutate({ archive: event.target.checked })} />
      <span><strong>Keep a private text archive</strong><small>Keep your expired text and captions for {settings.archive_days} days. Photos and poll answers expire.</small></span>
    </label>
    <label className="mom-check"><input type="checkbox" checked={settings.poll_updates} disabled={update.isPending}
      onChange={event => update.mutate({ poll_updates: event.target.checked })} />
      <span><strong>Tell me when a poll has results</strong><small>Receive one in-app update per poll. The Campus Moments notification preference still applies.</small></span>
    </label>
    {update.error && <p className="mom-error" role="alert">{update.error.message}</p>}
    <section className="mom-muted-list"><h3>Muted authors</h3>
      {mutes.isPending && <p role="status">Loading muted authors…</p>}
      {mutes.isError && <button className="interaction-button" onClick={() => void mutes.refetch()}>Retry loading muted authors</button>}
      {mutes.data?.length === 0 && <p className="mom-subtle">No muted authors.</p>}
      {mutes.data?.map(row => <div key={row.id}><span>{row.name}</span>
        <button className="interaction-button" aria-label={"Unmute " + row.name} disabled={unmute.isPending}
          onClick={() => unmute.mutate(row.id)}>Unmute</button></div>)}
      {unmute.error && <p className="mom-error" role="alert">{unmute.error.message}</p>}
    </section>
    <Link className="mom-link" to="/notifications">Notification preferences</Link>
  </InteractionDialog>;
}

function MyMoments({ open }: { open: (id: string) => void }) {
  const client = useQueryClient();
  const pages = useInfiniteQuery({
    queryKey: ["moments", "mine"], initialPageParam: 0, maxPages: 6,
    queryFn: ({ pageParam, signal }) => apiFetch<Own>(momentsPath + "/mine?after=" + pageParam, { signal }),
    getNextPageParam: last => last.next ?? undefined,
  });
  const active = pages.data?.pages.at(-1)?.active ?? [];
  const archive = pages.data?.pages.flatMap(page => page.archive) ?? [];
  const now = useVisibleDeadline(active.map(row => row.expires_at), () => void client.resetQueries({ queryKey: ["moments", "mine"] }));
  const [remove, setRemove] = useState<string>();
  const deletion = useMutation({
    mutationFn: (id: string) => apiFetch(momentsPath + "/" + id, { method: "DELETE" }),
    onSuccess: () => { setRemove(undefined); void client.resetQueries({ queryKey: ["moments"] }); },
  });
  return <>
    {pages.isPending && <p role="status" className="mom-state">Loading your Moments…</p>}
    {pages.isError && <div className="mom-state"><p role="alert">Couldn’t load your Moments.</p>
      <button className="interaction-button" onClick={() => void pages.refetch()}>Retry</button></div>}
    {pages.data && <section className="mom-own">
      <h2>Active Moments</h2>
      {active.length === 0 && <p className="mom-subtle">You don’t have any active Moments.</p>}
      <div className="mom-grid">{active.filter(row => Date.parse(row.expires_at) > now).map(row => "author" in row
        ? <MomentCard key={row.id} moment={row} open={() => open(row.id)} />
        : <article className="mom-card" key={row.id}><strong>{momentKinds[row.kind].name}</strong><p>{row.text}</p>
          <p className="mom-subtle">{audiences[row.audience].label}</p>
          <button className="interaction-button" onClick={() => setRemove(row.id)}>Delete Moment</button>
        </article>)}</div>
      {archive.length > 0 && <>
        <h2>Private text archive</h2>
        <ul className="mom-archive">{archive.map(row => <li key={row.id}><div>
          <small>{row.category} · {new Date(row.expired_at).toLocaleDateString()}</small>
          <p>{row.text}</p></div><button className="interaction-button" onClick={() => setRemove(row.id)}>Delete</button>
        </li>)}</ul>
      </>}
      {pages.hasNextPage && <button className="interaction-button" disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>More archived Moments</button>}
    </section>}
    {remove && <InteractionDialog title="Delete this Moment?" onClose={() => setRemove(undefined)} closeable={!deletion.isPending} className="mom-dialog">
      <p>This removes it from Campus Moments and your archive.</p>
      {deletion.error && <p className="mom-error" role="alert">{deletion.error.message}</p>}
      <button className="interaction-button primary" disabled={deletion.isPending} onClick={() => deletion.mutate(remove)}>Confirm deletion</button>
    </InteractionDialog>}
  </>;
}

export function MomentsPage() {
  const client = useQueryClient();
  const { data: me } = useQuery({ queryKey: ["me"], queryFn: () => apiFetch<Profile>("/api/v1/profile/me") });
  const settings = useQuery({ queryKey: ["moments", "settings"],
    queryFn: ({ signal }) => apiFetch<Settings>(momentsPath + "/settings", { signal }) });
  const [tab, setTab] = useState<Tab>("recent");
  const [category, setCategory] = useState(() =>
    new URLSearchParams(window.location.search).get("category") === "Music" ? "Music" : "");
  const [sort, setSort] = useState("recommended");
  const [composer, setComposer] = useState(false);
  const createTrigger = useRef<HTMLButtonElement>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [params, setParams] = useSearchParams();
  const open = params.get("open");
  const query = useInfiniteQuery({
    queryKey: ["moments", "feed", tab, category, sort], initialPageParam: 0, maxPages: 6,
    enabled: tab !== "mine" && Boolean(settings.data?.available),
    queryFn: ({ pageParam, signal }) => apiFetch<Page>(momentsPath + "?" + new URLSearchParams({
      view: tab, sort, after: String(pageParam), ...(category ? { category } : {}),
    }), { signal }),
    getNextPageParam: last => last.next ?? undefined,
  });
  const rows = [...new Map((query.data?.pages.flatMap(page => page.items) ?? []).map(row => [row.id, row])).values()];
  const now = useVisibleDeadline(rows.map(row => row.expires_at),
    () => void client.resetQueries({ queryKey: ["moments", "feed"] }));
  const visible = rows.filter(row => Date.parse(row.expires_at) > now);
  const [navigation, setNavigation] = useState<string[]>([]);
  const position = open ? navigation.indexOf(open) : -1;
  useEffect(() => {
    if (!open) return;
    setNavigation(previous => previous.includes(open) ? previous : visible.map(row => row.id));
  }, [open, visible.length]);

  function show(id: string) {
    setNavigation(visible.map(row => row.id));
    setParams({ open: id }, { replace: true });
  }

  return <div className="mom-shell">
    <Link className="mom-back" to="/discover"><ArrowLeft size={16} aria-hidden="true" /> Discover</Link>
    <header className="mom-hero">
      <span className="mom-symbol" data-kind="text"><Sparkles size={27} aria-hidden="true" /></span>
      <div><h1>Campus Moments</h1><p>Share a small part of your day with people on campus.</p></div>
      <div className="mom-hero-actions">
        <button className="interaction-button" disabled={!settings.data} onClick={() => setShowSettings(true)}>
          <Settings2 size={17} aria-hidden="true" /> Audience settings
        </button>
        <button ref={createTrigger} className="interaction-button primary" disabled={!settings.data?.available || !me} onClick={() => setComposer(true)}>
          <Plus size={19} aria-hidden="true" /> Create Moment
        </button>
      </div>
    </header>
    <nav className="mom-tabs" aria-label="Moments views">
      {(Object.entries(tabs) as [Tab, string][]).map(([key, label]) => <button className="interaction-button"
        key={key} type="button" aria-pressed={tab === key} onClick={() => setTab(key)}>{label}</button>)}
    </nav>
    {settings.isPending && <p role="status" className="mom-state">Loading Campus Moments…</p>}
    {settings.isError && <div className="mom-state"><p role="alert">Couldn’t load Campus Moments.</p>
      <button className="interaction-button" onClick={() => void settings.refetch()}>Retry</button></div>}
    {tab === "mine" ? <MyMoments open={show} /> : settings.data && (settings.data.available ? <>
      <div className="mom-filters">
        <label>Category<select value={category} onChange={event => setCategory(event.target.value)}>
          <option value="">All categories</option>{settings.data.categories.map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Sort by<select value={sort} onChange={event => setSort(event.target.value)}>
          <option value="recommended">For you</option><option value="chronological">Newest first</option>
        </select></label>
      </div>
      {query.isPending && <p role="status" className="mom-state">Loading Moments…</p>}
      {query.isError && <div className="mom-state"><p role="alert">Couldn’t load this feed.</p>
        <button className="interaction-button" onClick={() => void query.refetch()}>Retry</button></div>}
      {query.isSuccess && !visible.length && <div className="mom-state">
        {tab === "saved" ? <Bookmark size={24} aria-hidden="true" /> : <Sparkles size={24} aria-hidden="true" />}
        <h2>{tab === "saved" ? "No saved Moments" : tab === "unseen" ? "No unseen Moments" : "Nobody has shared a Moment you can see yet"}</h2>
        <p>{tab === "saved" ? "Saved Moments stay private and disappear when they expire."
          : category ? "Try another category." : "You can share a thought, poll or campus activity anytime."}</p>
      </div>}
      <div className="mom-grid">{visible.map((row: MomentItem) => <MomentCard key={row.id} moment={row} open={() => show(row.id)} />)}</div>
      {query.hasNextPage && <button className="interaction-button mom-more" disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>
        {query.isFetchingNextPage ? "Loading…" : "More Moments"}
      </button>}
    </> : <div className="mom-state">
      <h2>{settings.data.enabled ? "Campus Moments is paused" : "Participation is off"}</h2>
      <p>{!settings.data.enabled ? "You can turn Moments back on in Audience settings."
        : !settings.data.eligible ? "Moments needs an active, visible campus profile." : "Moments is paused during an anonymous Blind Match."}</p>
    </div>)}
    {composer && me && settings.data?.available && <MomentComposer user={me.user_id} settings={settings.data}
      onClose={() => {
        setComposer(false);
        window.requestAnimationFrame(() => createTrigger.current?.focus());
      }} onPublished={id => {
        setComposer(false); setTab("mine"); void client.invalidateQueries({ queryKey: ["moments"] }); show(id);
      }} />}
    {open && /^[a-f0-9]{32}$/.test(open) && <MomentViewer key={open} id={open} onClose={() => setParams({}, { replace: true })}
      previous={position > 0 ? () => setParams({ open: navigation[position - 1] }, { replace: true }) : undefined}
      next={position >= 0 && position < navigation.length - 1 ? () => setParams({ open: navigation[position + 1] }, { replace: true }) : undefined} />}
    {showSettings && settings.data && <MomentSettings settings={settings.data} onClose={() => setShowSettings(false)} />}
  </div>;
}
