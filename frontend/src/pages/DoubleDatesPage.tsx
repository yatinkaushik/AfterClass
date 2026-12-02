import { useEffect, useState } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowUpRight, Bookmark, Copy, HeartHandshake, MessageCircle, UsersRound } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { GroupChat } from "@/components/double-dates/GroupChat";
import { ActionError, Candidate, Confirm, PairEditor, ProfilePreview } from "@/components/double-dates/PairProfiles";
import { groupName, keys, path, useDoubleDateAction, type Group, type Hub, type PairCard } from "@/components/double-dates/data";
import { SafetyModal } from "@/components/SafetyModal";
import { apiFetch } from "@/lib/api";
import "@/styles/double-dates.css";

type Tab = "pair" | "discover" | "groups";
type Invitation = Hub["invitations"][number];

function RestrictedPair({ canDissolve }: { canDissolve: boolean }) {
  const action = useDoubleDateAction();
  const [leaving, setLeaving] = useState(false);
  return <section className="dd-card dd-stack">
    <h2>Pair activity is paused</h2>
    <p>Double Dates requires an active, visible profile for both friends.</p>
    <div className="dd-actions"><Link className="interaction-button" to="/profile?section=privacy">Review my visibility</Link>
      {canDissolve && <button className="interaction-button" onClick={() => setLeaving(true)}>Leave and dissolve pair</button>}</div>
    {leaving && <Confirm title="Dissolve your pair?" onClose={() => setLeaving(false)} busy={action.isPending}
      run={() => action.mutate({ at: "/pair", method: "DELETE" }, { onSuccess: () => setLeaving(false) })}>
      <p>Leaving closes the pair’s open groups, conversations and plans.</p><ActionError error={action.error} />
    </Confirm>}
  </section>;
}

function PairOnboarding({ invitations }: { invitations: Invitation[] }) {
  const [code, setCode] = useState("");
  const [posted, setPosted] = useState<{ id: string; code: string }>();
  const [copied, setCopied] = useState(false);
  const [withdraw, setWithdraw] = useState<Invitation>();
  const invites = useDoubleDateAction<{ id: string; code: string }>();
  const action = useDoubleDateAction();
  const claim = useDoubleDateAction();
  const outgoing = invitations.find(row => !row.incoming);
  const displayedCode = posted?.id === outgoing?.id ? posted?.code : undefined;
  function respond(id: string, kind: "accept" | "decline" | "withdraw") {
    action.mutate({ at: `/invitations/${id}/${kind}` }, { onSuccess: () => {
      setWithdraw(undefined);
      if (posted?.id === id) setPosted(undefined);
    } });
  }
  return <div className="dd-two-column dd-onboarding">
    <section className="dd-card dd-stack">
      <UsersRound size={23} aria-hidden="true" /><h2>Invite a friend</h2>
      <p>Send a one-use code directly to one friend from your campus. You’ll become a pair when they accept.</p>
      {outgoing ? <>
        <p className="dd-note" role="status">{outgoing.claimed ? "Waiting for your friend to accept" : "Invitation ready to share"}.
          Expires {new Date(outgoing.expires_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}.
        </p>
        {displayedCode && <div className="dd-form dd-stack">
          <label>Invitation code<input readOnly value={displayedCode} onFocus={e => e.target.select()} /></label>
          <button className="interaction-button dd-start" onClick={() => void navigator.clipboard?.writeText(displayedCode)
            .then(() => setCopied(true), () => setCopied(false))}>
            <Copy size={17} aria-hidden="true" />{copied ? "Copied" : "Copy code"}</button>
        </div>}
        <button className="interaction-button dd-start" onClick={() => setWithdraw(outgoing)}>Withdraw invitation</button>
      </> : <button className="interaction-button primary dd-start" disabled={invites.isPending}
        onClick={() => invites.mutate({ at: "/invitations" }, { onSuccess: result => { setPosted(result); setCopied(false); } })}>
        Create invitation
      </button>}
      <ActionError error={invites.error ?? action.error} />
    </section>
    <section className="dd-card dd-stack">
      <HeartHandshake size={24} aria-hidden="true" /><h2>Join a friend</h2>
      <p>Enter a code your friend shared with you, then choose whether to pair up.</p>
      <form className="dd-stack dd-form" onSubmit={e => {
        e.preventDefault();
        claim.mutate({ at: "/invitations/claim", body: { code } }, { onSuccess: () => setCode("") });
      }}>
        <label>Friend’s invitation code<input value={code} maxLength={80} autoComplete="off" autoCapitalize="none"
          spellCheck={false} onChange={e => setCode(e.target.value)} /></label>
        <button className="interaction-button primary dd-start" disabled={claim.isPending || !code.trim()}>Review invitation</button>
      </form>
      <ActionError error={claim.error} />
      {invitations.filter(row => row.incoming).map(row => <div className="dd-note dd-stack" key={row.id}>
        <strong>Incoming pair invitation</strong>
        <p>Accept if you’re ready to create a shared profile with the friend who gave you this code.</p>
        <div className="dd-actions">
          <button className="interaction-button primary" disabled={action.isPending} onClick={() => respond(row.id, "accept")}>
            Accept invitation</button>
          <button className="interaction-button" disabled={action.isPending} onClick={() => respond(row.id, "decline")}>Decline invitation</button>
        </div>
      </div>)}
    </section>
    {withdraw && <Confirm title="Withdraw this invitation?" onClose={() => setWithdraw(undefined)} busy={action.isPending}
      run={() => respond(withdraw.id, "withdraw")}>
      <p>Your friend will need a new code to pair up.</p><ActionError error={action.error} />
    </Confirm>}
  </div>;
}

function PairWorkspace({ hub, discover }: { hub: Hub; discover: () => void }) {
  const [edit, setEdit] = useState(false);
  const [confirmation, setConfirmation] = useState<"leave" | "photo">();
  const action = useDoubleDateAction();
  const pair = hub.pair;
  if (!pair) return <PairOnboarding invitations={hub.invitations} />;
  const review = pair.draft ?? pair.published;
  const target = confirmation === "photo" && review?.photo_id ? "/pair/photos/" + review.photo_id : "/pair";
  return <div className="dd-two-column">
    <section className="dd-card dd-stack">
      <div className="dd-card-heading"><h2>Your pair</h2>
        <span className="dd-pill">{pair.paused ? "Discovery paused" : pair.published ? "Published" : "Private draft"}</span>
      </div>
      <p>{pair.members.map(person => person.name).join(" & ")}</p>
      {review ? <ProfilePreview row={review} pair={pair.id} people={pair.members} prompts={hub.options.prompts} /> :
        <p className="dd-note">Add a few details other pairs can use to start a conversation.</p>}
      {pair.draft && <p className="dd-note" role="status">{pair.approved_by_you
        ? "You approved this draft. It will go live after your friend approves it."
        : "Review this draft. It will go live after both of you approve."}</p>}
      <div className="dd-sticky-actions">
        {pair.draft && !pair.approved_by_you && <button className="interaction-button primary" disabled={action.isPending}
          onClick={() => action.mutate({ at: "/pair/profile/approve", body: { version: pair.draft?.version } })}>Approve this profile</button>}
        <button className="interaction-button" onClick={() => setEdit(true)}>{review ? "Edit profile" : "Create pair profile"}</button>
        {pair.published && !pair.paused && <button className="interaction-button" onClick={discover}>Discover pairs <ArrowUpRight size={16} aria-hidden="true" /></button>}
      </div>
      <ActionError error={action.error} />
    </section>
    <section className="dd-card dd-stack dd-manage">
      <h2>Pair settings</h2>
      <p>Either friend can pause discovery or leave. Published changes need both approvals.</p>
      <div className="dd-actions">
        <button className="interaction-button" disabled={action.isPending}
          onClick={() => action.mutate({ at: "/pair/visibility", method: "PATCH", body: { paused: !pair.paused } })}>
          {pair.paused ? "Resume pair discovery" : "Pause pair discovery"}</button>
        <button className="interaction-button" onClick={() => setConfirmation("leave")}>Leave and dissolve pair</button>
        {review?.photo_id && <button className="interaction-button" onClick={() => setConfirmation("photo")}>Remove group photo</button>}
      </div>
      {pair.draft && pair.published && <details><summary>Currently published profile</summary>
        <ProfilePreview row={pair.published} pair={pair.id} prompts={hub.options.prompts} /></details>}
    </section>
    {edit && <PairEditor pair={pair} options={hub.options} onClose={() => setEdit(false)} />}
    {confirmation && <Confirm title={confirmation === "leave" ? "Dissolve your pair?" : "Remove this group photo?"}
      onClose={() => setConfirmation(undefined)} busy={action.isPending}
      run={() => action.mutate({ at: target, method: "DELETE" }, { onSuccess: () => setConfirmation(undefined) })}>
      <p>{confirmation === "leave" ? "Leaving closes the pair’s open groups, conversations and plans."
        : "The photo will become unavailable immediately. Both friends may need to approve a new draft."}</p>
      <ActionError error={action.error} />
    </Confirm>}
  </div>;
}

function PairDiscovery({ hub, goToPair, goToGroup }: { hub: Hub; goToPair: () => void; goToGroup: (id: string) => void }) {
  const [tab, setTab] = useState<"browse" | "saved" | "interest">("browse");
  const [confirm, setConfirm] = useState<{ card: PairCard; action: "decline" | "withdraw" }>();
  const ready = !!hub.pair?.published && !hub.pair.paused;
  const action = useDoubleDateAction<{ status?: string; group_id?: string }>();
  const feed = useInfiniteQuery({
    queryKey: [...keys, "feed", tab],
    queryFn: ({ pageParam, signal }) => {
      const query = new URLSearchParams({ saved: String(tab === "saved") });
      if (pageParam) query.set("after", pageParam);
      return apiFetch<{ items: PairCard[]; next: string | null }>(path + "/discover?" + query, { signal });
    },
    initialPageParam: "",
    enabled: ready && tab !== "interest",
    getNextPageParam: page => page.next ?? undefined,
    retry: false, gcTime: 0,
  });
  if (!ready) return <section className="dd-card dd-stack"><h2>Get ready to discover pairs</h2>
    <p>Two friends form a pair, approve their shared profile and turn on pair discovery.</p>
    <button className="interaction-button primary dd-start" onClick={goToPair}>Go to your pair</button>
  </section>;
  function interest(card: PairCard, verb: "propose" | "approve" | "decline" | "withdraw") {
    action.mutate({ at: `/pairs/${card.id}/interest`, body: {
      action: verb, own_version: hub.pair?.published?.version, target_version: card.version,
    } }, { onSuccess: result => { setConfirm(undefined); if (result?.group_id) goToGroup(result.group_id); } });
  }
  const items = tab === "interest" ? hub.interests.map(item => item.pair) : feed.data?.pages.flatMap(page => page.items) ?? [];
  return <section className="dd-stack" aria-label="Pair discovery">
    <nav className="dd-tabs" aria-label="Pair discovery views">
      {([["browse", "Browse pairs"], ["saved", "Saved pairs"], ["interest", "Pair interest"]] as const).map(([id, label]) =>
        <button className="interaction-button" aria-pressed={tab === id} onClick={() => setTab(id)} key={id}>{label}</button>)}
    </nav>
    <ActionError error={action.error} />
    {tab === "interest" && <p className="dd-note">The other pair sees your interest after both friends approve it.</p>}
    {tab !== "interest" && feed.isPending ? <p role="status">Loading pairs…</p> :
      tab !== "interest" && feed.isError ? <><p role="alert">Pairs are unavailable.</p><button className="interaction-button dd-start"
        onClick={() => void feed.refetch()}>Try again</button></> :
      !items.length && <p className="dd-note">{tab === "saved" ? "Save a pair to come back to their profile." : tab === "interest"
        ? "Pair likes and requests for your approval will appear here." : "There are no eligible pairs on this page. Try again later or see more pairs."}</p>}
    <div className="dd-two-column">
      {items.map((card, index) => {
        const request = tab === "interest" ? hub.interests[index] : hub.interests.find(row => row.pair.id === card.id && row.outgoing);
        const existing = hub.interests.find(row => row.pair.id === card.id && row.outgoing);
        const considering = request?.outgoing ? request : existing;
        return <Candidate key={card.id + (tab === "interest" && !request?.outgoing ? ":incoming" : "")}
          card={card} options={hub.options} actions={<div className="dd-stack">
            {request && <p className="dd-note">{request.outgoing
              ? request.status === "complete" ? "Both friends approved. Interest sent." : "Your pair is reviewing this interest."
              : "This pair expressed interest in meeting your pair."}</p>}
            <div className="dd-actions">
              {(!considering || !considering.approved_by_you) && <button className="interaction-button primary"
                disabled={action.isPending} onClick={() => interest(card, considering ? "approve" : "propose")}>
                {considering ? "Approve pair interest" : "Like pair"}</button>}
              {considering?.approved_by_you && <button className="interaction-button" disabled={action.isPending}
                onClick={() => setConfirm({ card, action: "withdraw" })}>Withdraw my approval</button>}
              {considering && !considering.approved_by_you && <button className="interaction-button" disabled={action.isPending}
                onClick={() => setConfirm({ card, action: "decline" })}>Decline pair interest</button>}
              {tab !== "interest" && <><button className="interaction-button" disabled={action.isPending}
                onClick={() => action.mutate({ at: `/pairs/${card.id}/bookmark`, method: "PUT", body: { action: card.saved ? "clear" : "save" } })}>
                <Bookmark size={16} aria-hidden="true" /> {card.saved ? "Remove save" : "Save pair"}</button>
                <button className="interaction-button" disabled={action.isPending}
                  onClick={() => action.mutate({ at: `/pairs/${card.id}/bookmark`, method: "PUT", body: { action: "pass" } })}>Pass</button></>}
            </div>
          </div>} />;
      })}
    </div>
    {tab !== "interest" && feed.hasNextPage && <button className="interaction-button dd-start" onClick={() => void feed.fetchNextPage()}
      disabled={feed.isFetchingNextPage}>More pairs</button>}
    {confirm && <Confirm title={confirm.action === "withdraw" ? "Withdraw your approval?" : "Decline this interest?"}
      onClose={() => setConfirm(undefined)} run={() => interest(confirm.card, confirm.action)} busy={action.isPending}>
      <p>This ends the current interest for your pair. The other pair sees no individual decision.</p><ActionError error={action.error} />
    </Confirm>}
  </section>;
}

function GroupReview({ group, hub, done }: { group: Group; hub: Hub; done: () => void }) {
  const action = useDoubleDateAction();
  const [decline, setDecline] = useState(false);
  const [report, setReport] = useState<Group["participants"][number]>();
  function respond(verb: "confirm" | "decline" | "withdraw") {
    action.mutate({ at: `/groups/${group.id}/consent`, body: { action: verb, revision: group.revision } },
      { onSuccess: () => { if (verb === "decline") done(); } });
  }
  return <section className="dd-stack dd-card" aria-label="Review Double Date group">
    <h2>Review your Double Date</h2>
    <p>Both pairs expressed interest. This opens a private group of four after everyone confirms. Any meeting is a separate decision.</p>
    {!!group.expires_at && <small className="dd-muted">Review by {new Date(group.expires_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}.</small>}
    <div className="dd-two-column">{group.pairs?.map(pair => <Candidate card={pair} options={hub.options} group={group.id} key={pair.id} />)}</div>
    {group.confirmed && <p role="status" className="dd-note">You confirmed your place. The chat opens when all four confirm.</p>}
    <ActionError error={action.error} />
    <div className="dd-sticky-actions">
      {group.confirmed ? <button className="interaction-button primary" onClick={() => respond("withdraw")} disabled={action.isPending}>
        Withdraw confirmation</button> : <button className="interaction-button primary" onClick={() => respond("confirm")} disabled={action.isPending}>Confirm my place</button>}
      <button className="interaction-button" onClick={() => setDecline(true)} disabled={action.isPending}>Decline group match</button>
    </div>
    <details className="dd-safety"><summary>Report or block a participant</summary>
      <div className="dd-actions">{group.participants.filter(person => person.id !== hub.me).map(person =>
        <button className="interaction-button" key={person.id} onClick={() => setReport(person)}>{person.name}</button>)}</div>
    </details>
    {decline && <Confirm title="Decline this proposed group?" onClose={() => setDecline(false)} busy={action.isPending} run={() => respond("decline")}>
      <p>The group will close quietly.</p><ActionError error={action.error} />
    </Confirm>}
    {report && <SafetyModal targetUserId={report.id} targetName={report.name} reportPath={path + `/groups/${group.id}/report`}
      onClose={() => setReport(undefined)} onActionComplete={kind => { if (kind === "block") done(); }} />}
  </section>;
}

function Groups({ hub, selected, select }: { hub: Hub; selected?: string; select: (id?: string) => void }) {
  const [archived, setArchived] = useState(false);
  const group = hub.groups.find(row => row.id === selected);
  const active = hub.groups.filter((row): row is Group => row.status !== "closed" && !!row.archived === archived);
  const ready = group?.status === "active";
  return <div className={`dd-group-layout${ready ? " dd-group-open" : ""}`}>
    <aside className="dd-card dd-stack dd-group-list">
      <div className="dd-card-heading"><h2>Double Date groups</h2><MessageCircle size={22} aria-hidden="true" /></div>
      <div className="dd-tabs">
        <button className="interaction-button" aria-pressed={!archived} onClick={() => setArchived(false)}>Current</button>
        <button className="interaction-button" aria-pressed={archived} onClick={() => setArchived(true)}>Archived</button>
      </div>
      {!active.length && <p>{archived ? "No archived groups." : "You’ll see proposed and confirmed groups here."}</p>}
      {active.map(item => <button className="dd-group-card" key={item.id} aria-pressed={item.id === selected} onClick={() => select(item.id)}>
        <strong>{groupName(item, hub.me)}</strong>
        <span>{item.status === "pending" ? "Review proposed group" : item.unread ? "Unread messages" : "Private group chat"}</span>
      </button>)}
      {hub.groups.some(item => item.status === "closed") && <p className="dd-muted">A previous Double Date group closed.</p>}
    </aside>
    {group?.status === "pending" ? <GroupReview hub={hub} group={group} done={() => select()} /> :
      ready ? <GroupChat key={group.id} group={group} me={hub.me} onBack={() => select()} /> :
      <section className="dd-card dd-empty-room"><UsersRound size={28} aria-hidden="true" />
        <h2>{selected ? "This group is unavailable" : "Choose a group"}</h2>
        <p>{selected ? "Your current groups are listed on this page." : "Open a group to review the proposal or join the conversation."}</p></section>}
  </div>;
}

export function DoubleDatesPage() {
  const [params, setParams] = useSearchParams();
  const tab: Tab = params.get("tab") === "discover" ? "discover" : params.get("tab") === "groups" ? "groups" : "pair";
  const selected = params.get("room") ?? undefined;
  const hub = useQuery({
    queryKey: [...keys, "hub"], queryFn: ({ signal }) => apiFetch<Hub>(path, { signal }), gcTime: 0, retry: false,
  });
  const refetch = hub.refetch;
  const expires = hub.data?.invitations.map(row => row.expires_at).concat(hub.data.groups
    .flatMap(row => row.status === "pending" && row.expires_at ? [row.expires_at] : []));
  const nearest = expires?.length ? Math.min(...expires.map(value => Date.parse(value))) : undefined;
  useEffect(() => {
    if (nearest === undefined) return;
    const timer = window.setTimeout(() => void refetch(), Math.min(Math.max(nearest - Date.now(), 1000), 2_147_483_647));
    return () => window.clearTimeout(timer);
  }, [nearest, refetch]);
  function navigate(value: Tab, room?: string) {
    setParams(value === "pair" ? {} : room ? { tab: value, room } : { tab: value });
  }
  return <div className="dd-page">
    <Link className="dd-back" to="/discover"><ArrowLeft size={17} aria-hidden="true" /> Discovery</Link>
    <header className="dd-hero">
      <div className="dd-hero-icon"><UsersRound size={32} aria-hidden="true" /></div>
      <div><h1>Double Dates</h1><p>Bring a friend, meet another pair, and find something all four of you would enjoy.</p></div>
    </header>
    <nav className="dd-tabs dd-nav" aria-label="Double Dates sections">
      {([["pair", "My pair"], ["discover", "Discover pairs"], ["groups", "Groups & plans"]] as const).map(([key, label]) =>
        <button key={key} className="interaction-button" aria-pressed={tab === key} onClick={() => navigate(key)}>{label}</button>)}
    </nav>
    {hub.isPending && <p className="dd-note" role="status">Loading Double Dates…</p>}
    {hub.isError && <section className="dd-card dd-stack"><p role="alert">{hub.error.message}</p>
      <button className="interaction-button dd-start" onClick={() => void hub.refetch()}>Try again</button>
      <Link className="dd-start" to="/profile?section=privacy">Review profile visibility</Link></section>}
    {hub.isSuccess && (hub.data.restricted ? <RestrictedPair canDissolve={hub.data.can_dissolve} />
      : tab === "pair" ? <PairWorkspace hub={hub.data} discover={() => navigate("discover")} />
      : tab === "discover" ? <PairDiscovery hub={hub.data} goToPair={() => navigate("pair")} goToGroup={id => navigate("groups", id)} />
      : <Groups hub={hub.data} selected={selected} select={id => navigate("groups", id)} />)}
  </div>;
}
