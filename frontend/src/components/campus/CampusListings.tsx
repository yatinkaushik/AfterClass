import { useState, type FormEvent } from "react";
import { SafetyModal } from "@/components/SafetyModal";
import {
  activityLabels, windowLabels, studyLabels, intentionLabels, dateInput, timeLabel, Options, QueryState,
  InviteButton, PeerCard, useHub, useHubAction, type Kind, type Listing, type ListedPeer, type PeoplePage,
} from "@/components/campus/HubControls";

function ListingEditor({ kind, listing, zone }: { kind: Kind; listing?: Listing; zone?: string }) {
  const [window, setWindow] = useState(listing?.details.window ?? "now");
  const action = useHubAction<Listing>();
  const path = "/listings/" + kind;
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const read = (key: string) => String(data.get(key) ?? "");
    const body = kind === "study" ? {
      topic: read("topic"), subjects: read("subjects"), skills: read("skills"), goals: read("goals"), cadence: read("cadence"),
    } : {
      activities: data.getAll("activity"), window, description: read("description"), intention: read("intention"),
      starts_at: window === "custom" ? new Date(read("start")).toISOString() : undefined,
      ends_at: window === "custom" ? new Date(read("end")).toISOString() : undefined,
    };
    action.mutate({ path, method: "PUT", body });
  }
  const details = listing?.details;
  return <section className="campus-hub-card">
    <h2>{kind === "availability" ? "Share availability" : "Academic visibility"}</h2>
    <p>{kind === "availability"
      ? "Choose when you’d like company. Share a general window and keep location and personal schedules private."
      : "Publish a study goal to browse and invite other students who opted in. Academic invitations open a separate conversation after acceptance."}</p>
    {listing && <div className="campus-hub-status">
      <strong>{listing.status === "active" ? "Shared" : listing.status === "paused" ? "Paused" : "Expired"}</strong>
      <span>{timeLabel(listing.expires_at, zone)}</span>
      <div className="campus-hub-actions">
        {listing.status !== "expired" && <button className="interaction-button" disabled={action.isPending}
          onClick={() => action.mutate({ method: "PATCH", path: path + "?paused=" + (listing.status !== "paused") })}>
          {listing.status === "paused" ? "Resume" : "Pause"}
        </button>}
        <button className="interaction-button" disabled={action.isPending}
          onClick={() => action.mutate({ method: "DELETE", path })}>Remove listing</button>
      </div>
    </div>}
    <details open={!listing}>
      <summary>{listing ? "Edit or renew listing" : "Choose what to share"}</summary>
      <form className="campus-hub-form" onSubmit={save}>
        {kind === "availability" ? <>
          <fieldset className="campus-hub-choices"><legend>Activities (up to five)</legend>
            {Object.entries(activityLabels).map(([key, label]) => <label key={key} className="engagement-check">
              <input type="checkbox" name="activity" value={key} defaultChecked={details?.activities?.some(v => v === key)} />{label}
            </label>)}
          </fieldset>
          <label>Availability window<select value={window} onChange={event => setWindow(event.target.value as typeof window)}>
            <Options labels={windowLabels} />
          </select></label>
          {window === "custom" && <>
            <p>Enter times in your device’s time zone, in 15-minute increments.</p>
            <label>Window starts<input name="start" type="datetime-local" step={900} required defaultValue={dateInput(listing?.starts_at)} /></label>
            <label>Window ends<input name="end" type="datetime-local" step={900} required defaultValue={dateInput(listing?.expires_at)} /></label>
          </>}
          <label>Connection intention<select name="intention" defaultValue={details?.intention ?? "friendship"}><Options labels={intentionLabels} /></select></label>
          <label>Description (optional)<textarea name="description" rows={2} maxLength={200} defaultValue={details?.description} /></label>
        </> : <>
          <label>Study focus<select name="topic" defaultValue={details?.topic ?? "general"}><Options labels={studyLabels} /></select></label>
          <label>Study intention<select name="cadence" defaultValue={details?.cadence ?? "once"}>
            <option value="once">One-time session</option><option value="recurring">Recurring interest</option>
          </select></label>
          <label>Subjects (optional)<input name="subjects" maxLength={120} defaultValue={details?.subjects} /></label>
          <label>Skills (optional)<input name="skills" maxLength={120} defaultValue={details?.skills} /></label>
          <label>Goals (optional)<textarea name="goals" rows={2} maxLength={200} defaultValue={details?.goals} /></label>
        </>}
        {action.error && <p role="alert">{action.error.message}</p>}
        <button className="interaction-button primary" disabled={action.isPending}>
          {kind === "availability" ? "Publish availability" : "Publish study listing"}
        </button>
      </form>
    </details>
  </section>;
}

export function CampusListings({ kind, zone }: { kind: Kind; zone?: string }) {
  const mine = useHub<Partial<Record<Kind, Listing>>>("/listings/me");
  const own = mine.data?.[kind];
  const [filters, setFilters] = useState("");
  const [after, setAfter] = useState<number>();
  const [safety, setSafety] = useState<ListedPeer>();
  const params = new URLSearchParams(filters);
  if (after) params.set("after", String(after));
  const browse = useHub<PeoplePage<ListedPeer>>(`/browse/${kind}?${params}`);
  return <div className="campus-hub-split">
    <div>
      <QueryState query={mine} label="your listing" />
      {mine.data && <ListingEditor key={JSON.stringify(own ?? kind)} kind={kind} listing={own} zone={zone} />}
    </div>
    <section className="campus-hub-stream">
      <div className="campus-hub-card">
        <h2>{kind === "availability" ? "Available students" : "Study buddies"}</h2>
        {kind === "availability" && <form className="campus-hub-form" onSubmit={event => {
          event.preventDefault();
          const fields = new URLSearchParams();
          for (const [key, value] of new FormData(event.currentTarget)) if (String(value).trim()) fields.set(key, String(value).trim());
          setAfter(undefined);
          setFilters(String(fields));
        }}>
          <div className="campus-hub-fields">
            <label>Filter by activity<select name="activity"><option value="">All activities</option><Options labels={activityLabels} /></select></label>
            <label>Filter by window<select name="window"><option value="">Any window</option><Options labels={windowLabels} /></select></label>
            <label>Filter by intention<select name="intention"><option value="">Any intention</option><Options labels={{ friendship: "Friendship", dating: "Dating" }} /></select></label>
            <label>Shared interest<input name="interest" maxLength={80} placeholder="e.g. Music" /></label>
          </div>
          <div className="campus-hub-actions">
            <button className="interaction-button">Apply campus filters</button>
            <button type="reset" className="interaction-button" onClick={() => { setAfter(undefined); setFilters(""); }}>Clear</button>
          </div>
        </form>}
      </div>
      <QueryState query={browse} label={kind === "availability" ? "available students" : "study buddies"} />
      {browse.data?.items.length === 0 && <p className="campus-hub-card">
        {kind === "study" && own?.status !== "active"
          ? "Publish or resume your study listing to browse study buddies."
          : "No eligible listings in this group. Check another group or come back as students share plans."}
      </p>}
      {browse.data?.items.map(person => <PeerCard key={person.user_id} person={person}
        actions={<>
          <InviteButton person={person} kind={kind} activities={person.details.activities} />
          <button className="interaction-button" onClick={() => setSafety(person)}>Safety</button>
        </>}>
        {kind === "availability" ? <>
          <strong>{person.details.activities?.map(key => activityLabels[key]).join(" · ")}</strong>
          <p>{person.details.window && windowLabels[person.details.window]} · Ends {timeLabel(person.expires_at, zone)}</p>
          {person.details.window === "custom" && person.starts_at && <p>Starts {timeLabel(person.starts_at, zone)}</p>}
          {person.overlap && <p className="campus-hub-common">Your activity and time window overlap.</p>}
          {person.details.description && <p>{person.details.description}</p>}
        </> : <>
          <strong>{person.details.topic && studyLabels[person.details.topic]} · {person.details.cadence === "once" ? "One-time" : "Recurring"}</strong>
          {person.details.subjects && <p>Subjects · {person.details.subjects}</p>}
          {person.details.skills && <p>Skills · {person.details.skills}</p>}
          {person.details.goals && <p>{person.details.goals}</p>}
        </>}
      </PeerCard>)}
      {browse.data?.next_after && <button className="interaction-button" onClick={() => setAfter(browse.data!.next_after!)}>Next listings</button>}
      {after && <button className="interaction-button" onClick={() => setAfter(undefined)}>First listings</button>}
    </section>
    {safety && <SafetyModal targetUserId={safety.user_id} targetName={safety.display_name} onClose={() => setSafety(undefined)}
      onActionComplete={() => void browse.refetch()} />}
  </div>;
}
