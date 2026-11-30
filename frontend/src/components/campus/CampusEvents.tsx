import { useState } from "react";
import { InteractionDialog } from "@/components/InteractionDialog";
import { SafetyModal } from "@/components/SafetyModal";
import {
  dateInput, intentionLabels, Options, PeerCard, InviteButton, QueryState, timeLabel, useHub, useHubAction,
  type Intention, type Peer, type PeoplePage,
} from "@/components/campus/HubControls";

const categories = {
  culture: "Cultural festivals", technical: "Technical festivals", club: "Club events",
  workshop: "Workshops", hackathon: "Hackathons", sports: "Sports", concert: "Concerts",
  competition: "Competitions", social: "Campus social activities",
};
type Event = {
  id: string; title: string; description: string; category: keyof typeof categories; venue: string;
  official_url: string | null; starts_at: string; ends_at: string; fictional: boolean;
  status: "draft" | "published" | "cancelled" | "rejected" | "expired";
  interest?: { discoverable: boolean; intention: Intention } | null;
};
const statuses = { draft: "Awaiting moderation", published: "Published", cancelled: "Cancelled",
  rejected: "Not published", expired: "Ended" };

function EventEditor({ draft, venues, onClose }: { draft?: Event; venues: string[]; onClose: () => void }) {
  const action = useHubAction();
  return <InteractionDialog title={draft ? "Edit campus event" : "Submit a campus event"}
    closeable={!action.isPending} onClose={onClose}>
    <form className="campus-hub-form" onSubmit={event => {
      event.preventDefault();
      const fields = new FormData(event.currentTarget);
      const read = (key: string) => String(fields.get(key) ?? "");
      action.mutate({ path: draft ? `/events/${draft.id}` : "/events", method: draft ? "PUT" : "POST",
        body: { title: read("title"), description: read("description"), category: read("category"),
          venue: read("venue"), official_url: read("official_url") || null,
          starts_at: new Date(read("starts_at")).toISOString(), ends_at: new Date(read("ends_at")).toISOString(),
        },
      }, { onSuccess: onClose });
    }}>
      <label>Event title<input name="title" minLength={4} maxLength={100} required defaultValue={draft?.title} /></label>
      <label>Description<textarea name="description" rows={3} minLength={8} maxLength={800} required defaultValue={draft?.description} /></label>
      <label>Category<select name="category" defaultValue={draft?.category ?? "club"}><Options labels={categories} /></select></label>
      <label>Public venue<select name="venue" defaultValue={draft?.venue ?? ""} required>
        <option value="">Choose a campus venue</option>
        {venues.map(venue => <option key={venue} value={venue}>{venue}</option>)}
      </select></label>
      <p>Enter event times in your device’s time zone.</p>
      <label>Event starts<input name="starts_at" type="datetime-local" required defaultValue={dateInput(draft?.starts_at)} /></label>
      <label>Event ends<input name="ends_at" type="datetime-local" required defaultValue={dateInput(draft?.ends_at)} /></label>
      <label>Official event link (optional)<input name="official_url" type="url" maxLength={500} defaultValue={draft?.official_url ?? ""} /></label>
      {action.error && <p role="alert">{action.error.message}</p>}
      <button className="interaction-button primary" disabled={action.isPending}>{draft ? "Save event changes" : "Submit for moderation"}</button>
    </form>
  </InteractionDialog>;
}

function Partners({ event, onClose }: { event: Event; onClose: () => void }) {
  const [after, setAfter] = useState<number>();
  const [safety, setSafety] = useState<Peer>();
  const people = useHub<PeoplePage<Peer>>(`/events/${event.id}/partners?after=${after ?? 0}`);
  return <InteractionDialog title="Find an event partner" onClose={onClose}>
    <p>{event.title}</p>
    <QueryState query={people} label="event partners" />
    {people.data?.items.length === 0 && <p>No eligible students have opted in to meet a partner for this event.</p>}
    {people.data?.items.map(peer => <PeerCard key={peer.user_id} person={peer} actions={<>
      <InviteButton kind="event" person={peer} eventId={event.id} />
      <button className="interaction-button" onClick={() => setSafety(peer)}>Safety</button>
    </>} />)}
    {!!people.data?.next_after && <button className="interaction-button" onClick={() => setAfter(people.data!.next_after!)}>More partners</button>}
    {safety && <SafetyModal targetUserId={safety.user_id} targetName={safety.display_name} onClose={() => setSafety(undefined)}
      onActionComplete={() => void people.refetch()} />}
  </InteractionDialog>;
}

function EventCard({ row, zone, admin, edit }: { row: Event; zone?: string; admin: boolean; edit: () => void }) {
  const action = useHubAction();
  const [partners, setPartners] = useState(false);
  const [cancel, setCancel] = useState(false);
  return <article className="campus-hub-card">
    <div className="campus-hub-status"><span>{categories[row.category]}</span><strong>{statuses[row.status]}</strong></div>
    <h3>{row.title}</h3>
    {row.fictional && <p className="campus-hub-common">Fictional demo event</p>}
    <p>{row.description}</p>
    <p>{row.venue} · {timeLabel(row.starts_at, zone)}<br />Ends {timeLabel(row.ends_at, zone)}</p>
    {row.official_url && <a className="interaction-button" href={row.official_url} target="_blank" rel="noopener noreferrer">Official event page</a>}
    {admin && (row.status === "draft" || row.status === "published") && <div className="campus-hub-actions">
      <button className="interaction-button" onClick={edit}>Edit event</button>
      {row.status === "draft" && <button className="interaction-button primary" disabled={action.isPending}
        onClick={() => action.mutate({ path: `/events/${row.id}/publish`, method: "POST" })}>Publish event</button>}
      <button className="interaction-button" onClick={() => setCancel(true)}>{row.status === "draft" ? "Reject submission" : "Cancel event"}</button>
    </div>}
    {cancel && <InteractionDialog title={row.status === "draft" ? "Reject this submission?" : "Cancel this campus event?"}
      onClose={() => setCancel(false)} closeable={!action.isPending}>
      {row.status !== "draft" && <p>Cancellation closes partner discovery and notifies interested students according to their settings.</p>}
      <button className="interaction-button primary" disabled={action.isPending} onClick={() =>
        action.mutate({ path: `/events/${row.id}/cancel`, method: "POST" }, { onSuccess: () => setCancel(false) })}>
        {row.status === "draft" ? "Confirm rejection" : "Confirm cancellation"}
      </button>
      {action.error && <p role="alert">{action.error.message}</p>}
    </InteractionDialog>}
    {row.status === "published" && <details>
      <summary>{row.interest ? row.interest.discoverable ? "Partner discovery is on" : "Interest saved privately" : "Save attendance interest"}</summary>
      <form key={JSON.stringify(row.interest)} className="campus-hub-form" onSubmit={event => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        action.mutate({ path: `/events/${row.id}/interest`, method: "PUT",
          body: { discoverable: data.has("discoverable"), intention: data.get("intention") } });
      }}>
        <p>Your interest is private unless you choose to appear to eligible students who also opt in.</p>
        <label>Partner intention<select name="intention" defaultValue={row.interest?.intention ?? "friendship"}>
          <Options labels={intentionLabels} />
        </select></label>
        <label className="engagement-check"><input name="discoverable" type="checkbox" defaultChecked={row.interest?.discoverable} />
          Opt in to event partner discovery</label>
        <div className="campus-hub-actions">
          <button className="interaction-button primary" disabled={action.isPending}>Save interest</button>
          {row.interest && <button type="button" className="interaction-button" disabled={action.isPending}
            onClick={() => action.mutate({ path: `/events/${row.id}/interest`, method: "DELETE" })}>Withdraw interest</button>}
        </div>
      </form>
      {row.interest?.discoverable && <button className="interaction-button" onClick={() => setPartners(true)}>Find a partner</button>}
    </details>}
    {row.status !== "published" && row.interest && <button className="interaction-button" disabled={action.isPending}
      onClick={() => action.mutate({ path: `/events/${row.id}/interest`, method: "DELETE" })}>Withdraw interest</button>}
    {partners && row.status === "published" && <Partners event={row} onClose={() => setPartners(false)} />}
  </article>;
}

export function CampusEvents({ zone, venues, admin }: { zone?: string; venues: string[]; admin: boolean }) {
  const [category, setCategory] = useState("");
  const [before, setBefore] = useState<string>();
  const [editor, setEditor] = useState<Event | "new">();
  const params = new URLSearchParams();
  if (category) params.set("category", category);
  if (before) params.set("before", before);
  const events = useHub<{ items: Event[]; next_before: string | null }>(`/events?${params}`);
  return <section className="campus-hub-stream">
    <div className="campus-hub-card">
      <h2>Campus Events</h2>
      <p>Browse events published by your campus moderators, or send a suggestion for review.</p>
      <div className="campus-hub-actions campus-hub-form">
        <label>Event category<select value={category} onChange={event => { setCategory(event.target.value); setBefore(undefined); }}>
          <option value="">All events</option><Options labels={categories} />
        </select></label>
        <button className="interaction-button primary" onClick={() => setEditor("new")}>{admin ? "Create event draft" : "Suggest an event"}</button>
      </div>
    </div>
    <QueryState query={events} label="campus events" />
    {events.data?.items.length === 0 && <p className="campus-hub-card">No campus events in this category yet.</p>}
    <div className="campus-hub-grid">{events.data?.items.map(row =>
      <EventCard row={row} key={row.id} zone={zone} admin={admin} edit={() => setEditor(row)} />)}
    </div>
    <div className="campus-hub-actions">
      {before && <button className="interaction-button" onClick={() => setBefore(undefined)}>Newest events</button>}
      {events.data?.next_before && <button className="interaction-button" onClick={() => setBefore(events.data!.next_before!)}>Older events</button>}
    </div>
    {editor && <EventEditor draft={editor === "new" ? undefined : editor} venues={venues} onClose={() => setEditor(undefined)} />}
  </section>;
}
