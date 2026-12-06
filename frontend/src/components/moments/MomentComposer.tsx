import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Camera, Plus } from "lucide-react";
import { InteractionDialog } from "@/components/InteractionDialog";
import { apiFetch } from "@/lib/api";
import { readMomentDraft, writeMomentDraft } from "@/lib/momentDrafts";
import { MomentContent, momentKinds } from "./MomentDisplay";
import { audiences, freshDraft, momentsPath, type Audience, type Connection, type Draft, type Kind, type MomentItem, type Settings } from "./types";

type Selection = Pick<Draft, "audience" | "recipient_ids">;

export function AudienceFields({ value, update, connections, needsConfirmation, confirmed, confirm }: {
  value: Selection; update: (value: Selection) => void; connections?: Connection[];
  needsConfirmation: boolean; confirmed: boolean; confirm: (value: boolean) => void;
}) {
  const name = useId();
  return <fieldset className="mom-audience">
    <legend>Who can see it?</legend>
    {(Object.keys(audiences) as Audience[]).map(audience => <label className="mom-check" key={audience}>
      <input type="radio" name={name} value={audience} checked={value.audience === audience}
        onChange={() => { update({ audience, recipient_ids: [] }); confirm(false); }} />
      <span><strong>{audiences[audience].label}</strong><small>{audiences[audience].detail}</small></span>
    </label>)}
    {value.audience === "selected" && <div className="mom-connections">
      {!connections ? <p className="mom-subtle" role="status">Loading eligible connections…</p>
        : !connections.length ? <p className="mom-subtle">You don’t have any eligible connections to select yet.</p>
          : connections.map(person => <label className="mom-check" key={person.id}>
            <input type="checkbox" checked={value.recipient_ids.includes(person.id)}
              disabled={value.recipient_ids.length >= 20 && !value.recipient_ids.includes(person.id)}
              onChange={event => {
                const selected = event.target.checked ? [...value.recipient_ids, person.id] : value.recipient_ids.filter(id => id !== person.id);
                update({ ...value, recipient_ids: selected }); confirm(false);
              }} />
            <span>{person.name}<small>{person.kind === "match" ? "Romantic match" : "Campus Hub connection"}</small></span>
          </label>)}
    </div>}
    {needsConfirmation && <label className="mom-check mom-consent">
      <input type="checkbox" required checked={confirmed} onChange={event => confirm(event.target.checked)} />
      I agree to share this Moment with the wider audience.
    </label>}
  </fieldset>;
}

export function MomentComposer({ user, settings, onClose, onPublished }: {
  user: number; settings: Settings; onClose: () => void; onPublished: (id: string) => void;
}) {
  const [draft, setDraft] = useState(() => readMomentDraft(user) ?? freshDraft());
  const [confirmed, setConfirmed] = useState(false);
  const [file, setFile] = useState<File>();
  const [previewUrl, setPreviewUrl] = useState<string>();
  const [review, setReview] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const attempt = useRef<{ signature: string; id: string }>(null);
  const staged = useRef<{ file: File; id: string }>(null);
  const submitting = useRef(false);
  const connections = useQuery({ queryKey: ["moments", "connections"], enabled: draft.audience === "selected",
    queryFn: ({ signal }) => apiFetch<Connection[]>(momentsPath + "/connections", { signal }) });

  useEffect(() => {
    if (!file) { setPreviewUrl(undefined); return; }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function update(values: Partial<Draft>) {
    setDraft(current => {
      const next = { ...current, ...values };
      writeMomentDraft(user, next);
      return next;
    });
    setError("");
  }

  function preview(event: FormEvent) {
    event.preventDefault();
    if (["text", "poll"].includes(draft.kind) && !draft.text.trim()) { setError("Write something to share."); return; }
    if (draft.kind === "poll") {
      const options = draft.options.map(option => option.trim().toLowerCase());
      if (options.includes("") || new Set(options).size !== options.length) { setError("Enter different poll options."); return; }
    }
    if (draft.kind === "photo" && !file) { setError("Choose a photo to preview."); return; }
    if (draft.audience === "selected" && draft.recipient_ids.length === 0) { setError("Choose who to share this with."); return; }
    setReview(true);
    setError("");
  }

  async function publish() {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      if (draft.kind === "photo" && file && file !== staged.current?.file) {
        const { id } = await apiFetch<{ id: string }>(momentsPath + "/photo", {
          method: "POST", body: file, headers: { "Content-Type": file.type },
        });
        staged.current = { id, file };
      }
      const signature = JSON.stringify({
        kind: draft.kind, category: draft.category, text: draft.text, audience: draft.audience,
        recipient_ids: draft.audience === "selected" ? draft.recipient_ids : [],
        confirm_broader: confirmed, photo_id: draft.kind === "photo" ? staged.current?.id : undefined,
        options: draft.kind === "poll" ? draft.options : [],
        music: draft.kind === "music" ? { track: draft.track, artist: draft.artist, album: draft.album, link: draft.link } : undefined,
        activity: draft.kind === "activity" ? draft.activity : undefined,
      });
      if (attempt.current?.signature !== signature) attempt.current = { signature, id: crypto.randomUUID() };
      const { id } = await apiFetch<{ id: string }>(momentsPath, {
        method: "POST", body: JSON.stringify({ ...JSON.parse(signature), client_id: attempt.current.id }),
      });
      writeMomentDraft(user, undefined);
      onPublished(id);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn’t publish this Moment.");
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  return <InteractionDialog title={review ? "Preview your Moment" : "Create a Moment"} onClose={onClose} closeable={!busy} className="mom-dialog">
    {review ? <>
      <MomentContent kind={draft.kind} text={draft.text} content={draft} photo={draft.kind === "photo" ? previewUrl : null} />
      {draft.kind === "poll" && <ul className="mom-preview-poll">{draft.options.map((option, index) => <li key={index}>{option}</li>)}</ul>}
      <p className="mom-subtle">{audiences[draft.audience].label} · Available for {settings.hours} hours</p>
      {error && <p role="alert" className="mom-error">{error}</p>}
      <footer className="mom-dialog-actions">
        <button type="button" className="interaction-button" disabled={busy} onClick={() => { setReview(false); setError(""); }}>
          <ArrowLeft size={16} /> Edit draft
        </button>
        <button type="button" className="interaction-button primary" disabled={busy} onClick={() => void publish()}>
          {busy ? "Publishing…" : error ? "Retry publish" : "Publish Moment"}
        </button>
      </footer>
    </> : <form className="mom-form" onSubmit={preview}>
      <fieldset><legend>Moment type</legend>
        <div className="mom-type-grid">{(Object.keys(momentKinds) as Kind[]).map(kind => {
          const choice = momentKinds[kind];
          return <button type="button" key={kind} className="interaction-button" aria-pressed={draft.kind === kind} onClick={() => update({ kind })}>
            <choice.icon size={17} aria-hidden="true" /> {choice.name}
          </button>;
        })}</div>
      </fieldset>
      <label>Category<select value={draft.category} onChange={event => update({ category: event.target.value })}>
        {settings.categories.map(category => <option key={category}>{category}</option>)}
      </select></label>
      {draft.kind === "photo" && <label className="mom-upload"><Camera size={16} aria-hidden="true" />
        Photo <input type="file" accept="image/jpeg,image/png,image/webp" onChange={event => {
          const image = event.target.files?.[0];
          setFile(image); staged.current = null;
          setError(image && image.size > 8 * 1024 * 1024 ? "Choose a still image under 8 MB." : "");
        }} />
        {file && <small>{file.name}</small>}
        {!file && <small>Choose the photo again if you reopened the draft.</small>}
      </label>}
      {draft.kind === "music" && <div className="mom-music-fields">
        {(["track", "artist", "album", "link"] as const).map(field => <label key={field}>
          {{ track: "Track title", artist: "Artist", album: "Album (optional)", link: "Music link (optional)" }[field]}
          <input type={field === "link" ? "url" : "text"} value={draft[field]} maxLength={field === "link" ? 500 : 100}
            required={field === "track" || field === "artist"} onChange={event => update({ [field]: event.target.value })} />
        </label>)}
      </div>}
      {draft.kind === "activity" && <label>Campus activity<select value={draft.activity} onChange={event => update({ activity: event.target.value })}>
        {settings.activities.map(activity => <option key={activity}>{activity}</option>)}
      </select></label>}
      <label>{draft.kind === "poll" ? "Poll question" : draft.kind === "text" ? "Moment text" : "Caption (optional)"}
        <textarea rows={3} required={draft.kind === "text" || draft.kind === "poll"} maxLength={settings.text_limit}
          value={draft.text} onChange={event => update({ text: event.target.value })} />
        <small className="mom-subtle">{draft.text.length}/{settings.text_limit} · Keep contact details and private schedules out.</small>
      </label>
      {draft.kind === "poll" && <fieldset><legend>Poll options</legend>
        {draft.options.map((option, index) => <div className="mom-option-field" key={index}>
          <label>Option {index + 1}<input maxLength={80} required value={option}
            onChange={event => update({ options: draft.options.map((previous, i) => i === index ? event.target.value : previous) })} /></label>
          {index >= 2 && <button className="interaction-button" type="button" onClick={() => update({
            options: draft.options.filter((_, i) => i !== index),
          })} aria-label={"Remove option " + (index + 1)}>Remove</button>}
        </div>)}
        {draft.options.length < 4 && <button type="button" className="interaction-button"
          onClick={() => update({ options: [...draft.options, ""] })}><Plus size={15} /> Add option</button>}
      </fieldset>}
      {connections.isError && <p role="alert" className="mom-error">Couldn’t load connections.
        <button type="button" className="interaction-button" onClick={() => void connections.refetch()}>Retry</button>
      </p>}
      <AudienceFields value={draft} update={update} connections={connections.data} confirm={setConfirmed} confirmed={confirmed}
        needsConfirmation={draft.audience === "campus"} />
      {error && <p role="alert" className="mom-error">{error}</p>}
      <footer className="mom-dialog-actions">
        <button type="button" className="interaction-button" onClick={onClose}>Save draft & close</button>
        <button type="submit" className="interaction-button primary">Preview</button>
      </footer>
      <button type="button" className="mom-link" onClick={() => { writeMomentDraft(user, undefined); onClose(); }}>Discard draft</button>
    </form>}
  </InteractionDialog>;
}

export function AudienceEditor({ moment, onClose, onSave }: {
  moment: MomentItem; onClose: () => void; onSave: () => void;
}) {
  const [value, setValue] = useState<Selection>({ audience: moment.audience, recipient_ids: moment.recipient_ids ?? [] });
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const connections = useQuery({ queryKey: ["moments", "connections"], enabled: value.audience === "selected",
    queryFn: ({ signal }) => apiFetch<Connection[]>(momentsPath + "/connections", { signal }) });
  const recipients = value.recipient_ids.filter(id => connections.data?.some(connection => connection.id === id));
  const broader = moment.audience === "selected"
    ? value.audience !== "selected" || recipients.some(id => !moment.recipient_ids?.includes(id))
    : value.audience === "campus" && moment.audience !== "campus"
      || value.audience === "selected" && connections.data?.some(connection => connection.kind === "campus" && recipients.includes(connection.id));

  return <InteractionDialog title="Change Moment audience" onClose={onClose} closeable={!busy} className="mom-dialog">
    <form className="mom-form" onSubmit={async event => {
      event.preventDefault();
      setBusy(true); setError("");
      try {
        await apiFetch(momentsPath + "/" + moment.id + "/audience", {
          method: "PUT", body: JSON.stringify({ audience: value.audience,
            recipient_ids: value.audience === "selected" ? recipients : [], confirm_broader: confirmed }),
        });
        onSave();
      } catch (failure) {
        setError(failure instanceof Error ? failure.message : "Couldn’t change the audience.");
      } finally {
        setBusy(false);
      }
    }}>
      <AudienceFields value={value} update={setValue} connections={connections.data} confirm={setConfirmed} confirmed={confirmed}
        needsConfirmation={Boolean(broader)} />
      {connections.isError && <button type="button" className="interaction-button" onClick={() => void connections.refetch()}>Retry loading connections</button>}
      {error && <p role="alert" className="mom-error">{error}</p>}
      <button className="interaction-button primary" disabled={busy || value.audience === "selected" && !recipients.length}>Save audience</button>
    </form>
  </InteractionDialog>;
}
