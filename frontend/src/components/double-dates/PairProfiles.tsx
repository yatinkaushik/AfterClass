import { useState, type FormEvent, type ReactNode } from "react";
import { HeartHandshake, UserRound } from "lucide-react";
import { ChatAvatar } from "@/components/chat/ChatElements";
import { InteractionDialog } from "@/components/InteractionDialog";
import { SafetyModal } from "@/components/SafetyModal";
import { media, path, useDoubleDateAction, type Hub, type PairCard, type Person, type Revision } from "./data";

export function ActionError({ error }: { error: Error | null }) {
  return error && <p role="alert" className="campus-error">{error.message}</p>;
}

export function Confirm({ title, children, run, onClose, busy }: {
  title: string; children: ReactNode; run: () => void; onClose: () => void; busy: boolean;
}) {
  return <InteractionDialog title={title} closeable={!busy} onClose={onClose}>
    {children}
    <div className="dd-actions">
      <button className="interaction-button" onClick={onClose} disabled={busy}>Go back</button>
      <button className="interaction-button primary" onClick={run} disabled={busy}>Confirm</button>
    </div>
  </InteractionDialog>;
}

export function People({ people, pair, group }: { people: Person[]; pair?: string; group?: string }) {
  return <div className="dd-people">
    {people.map(person => <div className="dd-person" key={person.id}>
      <ChatAvatar name={person.name} photo={person.avatar && (pair || person.pair_id)
        ? media(pair ?? person.pair_id!, "avatar", person.id, group) : undefined} />
      <div className="dd-person-name"><span>{person.name}</span>
        {!!person.interests?.length && <small>{person.interests.slice(0, 2).join(" · ")}</small>}
      </div>
    </div>)}
  </div>;
}

export function ProfilePreview({ row, pair, people, prompts, group }: {
  row: Revision; pair: string; people?: Person[]; prompts: Hub["options"]["prompts"]; group?: string;
}) {
  return <div className="dd-stack">
    <div><h3>{row.name}</h3><p className="dd-preline">{row.intro}</p></div>
    {people && <People people={people} pair={pair} group={group} />}
    {row.photo_id && <img className="dd-photo" alt={`Group photograph for ${row.name}`}
      src={media(pair, "photo", row.photo_id, group)} loading="lazy" />}
    {row.interests.length > 0 && <ul className="dd-chips" aria-label="Shared interests">
      {row.interests.map(value => <li key={value}>{value}</li>)}</ul>}
    <dl className="dd-details">
      {!!row.activities.length && <div><dt>Activities</dt><dd>{row.activities.join(", ")}</dd></div>}
      <div><dt>Budget per person</dt><dd>{row.budget}</dd></div>
      {!!row.availability.length && <div><dt>Generally free</dt><dd>{row.availability.join(", ")}</dd></div>}
      {row.date_preference && <div><dt>Date preferences</dt><dd>{row.date_preference}</dd></div>}
    </dl>
    {Object.entries(row.prompts).map(([id, value]) => <blockquote className="dd-prompt" key={id}>
      <strong>{prompts[id]}</strong><p>{value}</p>
    </blockquote>)}
  </div>;
}

function Checks({ title, values, chosen, limit, change }: {
  title: string; values: string[]; chosen: string[]; limit: number; change: (values: string[]) => void;
}) {
  return <fieldset className="dd-checks">
    <legend>{title}</legend>
    {values.map(value => <label key={value}>
      <input type="checkbox" checked={chosen.includes(value)} disabled={chosen.length >= limit && !chosen.includes(value)}
        onChange={(event) => change(event.target.checked ? [...chosen, value] : chosen.filter(v => v !== value))} />
      {value}
    </label>)}
  </fieldset>;
}

export function PairEditor({ pair, options, onClose }: {
  pair: NonNullable<Hub["pair"]>; options: Hub["options"]; onClose: () => void;
}) {
  const initial = pair.draft ?? pair.published;
  const [name, setName] = useState(initial?.name ?? "");
  const [intro, setIntro] = useState(initial?.intro ?? "");
  const [interests, setInterests] = useState(initial?.interests.join(", ") ?? "");
  const [activities, setActivities] = useState(initial?.activities ?? []);
  const [budget, setBudget] = useState(initial?.budget ?? "Flexible");
  const [availability, setAvailability] = useState(initial?.availability ?? []);
  const [datePreference, setDatePreference] = useState(initial?.date_preference ?? "");
  const [prompts, setPrompts] = useState(initial?.prompts ?? {});
  const [photo, setPhoto] = useState(initial?.photo_id ?? null);
  const mutate = useDoubleDateAction();
  const upload = useDoubleDateAction<{ id: string }>();
  const busy = mutate.isPending || upload.isPending;

  function submit(event: FormEvent) {
    event.preventDefault();
    mutate.mutate({ at: "/pair/profile", method: "PUT", body: {
      name, intro, interests: interests.split(",").map(value => value.trim()).filter(Boolean),
      activities, budget, availability, date_preference: datePreference,
      prompts, photo_id: photo, base_version: initial?.version ?? null,
    } }, { onSuccess: onClose });
  }

  return <InteractionDialog title="Edit pair profile" onClose={onClose} closeable={!busy} className="dd-dialog">
    <form className="dd-stack dd-form" onSubmit={submit}>
      <p>Both friends review and approve the same draft before it goes live.</p>
      <label>Pair name<input value={name} minLength={2} maxLength={60} required onChange={e => setName(e.target.value)} /></label>
      <label>Introduction<textarea value={intro} minLength={5} maxLength={320} required rows={3} onChange={e => setIntro(e.target.value)} /></label>
      <label>Shared interests, separated by commas<input value={interests} maxLength={330} onChange={e => setInterests(e.target.value)} /></label>
      <Checks title="Preferred activities" values={options.activities} chosen={activities} limit={5} change={setActivities} />
      <label>Budget per person<select value={budget} onChange={e => setBudget(e.target.value)}>
        {options.budgets.map(value => <option key={value}>{value}</option>)}</select></label>
      <Checks title="General availability" values={options.windows} chosen={availability} limit={4} change={setAvailability} />
      <label>What makes a good group date? (optional)<input value={datePreference} maxLength={100}
        onChange={e => setDatePreference(e.target.value)} /></label>
      <details open={Object.keys(prompts).length > 0 || undefined}>
        <summary>Pair prompts (up to three)</summary>
        {Object.entries(options.prompts).map(([key, label]) => <label className="dd-prompt-field" key={key}>{label}
          <textarea rows={2} maxLength={160} value={prompts[key] ?? ""} disabled={!prompts[key] && Object.values(prompts).filter(Boolean).length >= 3}
            onChange={e => {
              const next = { ...prompts };
              if (e.target.value) next[key] = e.target.value; else delete next[key];
              setPrompts(next);
            }} /></label>)}
      </details>
      <div className="dd-stack">
        <label>Optional group photo
          <input type="file" accept="image/jpeg,image/png,image/webp" disabled={busy}
            onChange={e => {
              const file = e.target.files?.[0];
              if (file) upload.mutate({ at: "/pair/photos", options: {
                body: file, headers: { "Content-Type": file.type },
              } }, { onSuccess: result => setPhoto(result.id) });
            }} />
        </label>
        <p className="dd-muted">Use a photo everyone pictured has agreed to share.</p>
        {photo && <><img className="dd-photo" src={media(pair.id, "photo", photo)} alt="Group photo preview" />
          <button className="interaction-button dd-start" type="button" disabled={busy} onClick={() => setPhoto(null)}>Exclude from this draft</button></>}
      </div>
      <ActionError error={upload.error ?? mutate.error} />
      <div className="dd-sticky-actions"><button className="interaction-button primary" type="submit" disabled={busy}>
        {busy ? "Saving…" : "Send draft for review"}</button></div>
    </form>
  </InteractionDialog>;
}

export function Candidate({ card, options, actions, group }: {
  card: PairCard; options: Hub["options"]; actions?: ReactNode; group?: string;
}) {
  const [report, setReport] = useState<Person | "pair">();
  const target = report === "pair" ? card.members[0] : report;
  return <article className="dd-card dd-stack">
    <ProfilePreview row={card} pair={card.id} people={card.members} prompts={options.prompts} group={group} />
    {!!card.shared?.length && <p className="dd-overlap"><HeartHandshake size={17} aria-hidden="true" /> Both pairs enjoy {card.shared.join(", ")}.</p>}
    {actions}
    {!group && <details className="dd-safety">
      <summary>Safety options</summary>
      <div className="dd-actions">
        <button className="interaction-button" onClick={() => setReport("pair")}>Report pair</button>
        {card.members.map(person => <button key={person.id} className="interaction-button"
          onClick={() => setReport(person)}><UserRound size={16} aria-hidden="true" />{person.name}</button>)}
      </div>
    </details>}
    {target && <SafetyModal targetUserId={target.id} targetName={target.name}
      onClose={() => setReport(undefined)} reportTitle={report === "pair" ? "Report pair" : undefined}
      reportPath={path + `/pairs/${card.id}${report === "pair" ? "" : `/people/${target.id}`}/report`} />}
  </article>;
}
