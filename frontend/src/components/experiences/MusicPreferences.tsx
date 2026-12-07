import { useState, type ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { InteractionDialog } from "@/components/InteractionDialog";
import { apiFetch } from "@/lib/api";
import type { Profile } from "@/types/api";
import type { MusicTaste, Recording } from "./data";

function OrderedFields<T>({ label, values, limit, update, blank, render }: {
  label: string; values: T[]; limit: number; update: (items: T[]) => void; blank: () => T;
  render: (item: T, index: number, change: (value: T) => void) => ReactNode;
}) {
  function move(index: number, direction: number) {
    const next = [...values];
    [next[index], next[index + direction]] = [next[index + direction], next[index]];
    update(next);
  }
  return <fieldset className="experience-fields experience-list-fields">
    <legend>{label}</legend>
    {values.map((value, index) => <div className="experience-entry" key={index}>
      {render(value, index, item => update(values.map((old, at) => index === at ? item : old)))}
      <div className="experience-entry-actions">
        <button type="button" className="interaction-button" disabled={index === 0} onClick={() => move(index, -1)}
          aria-label={"Move " + label + " " + (index + 1) + " up"}><ArrowUp size={16} aria-hidden="true" /></button>
        <button type="button" className="interaction-button" disabled={index === values.length - 1} onClick={() => move(index, 1)}
          aria-label={"Move " + label + " " + (index + 1) + " down"}><ArrowDown size={16} aria-hidden="true" /></button>
        <button type="button" className="interaction-button" onClick={() => update(values.filter((_, at) => at !== index))}
          aria-label={"Remove " + label + " " + (index + 1)}><Trash2 size={16} aria-hidden="true" /></button>
      </div>
    </div>)}
    {values.length < limit && <button type="button" className="interaction-button" onClick={() => update([...values, blank()])}>
      <Plus size={15} aria-hidden="true" /> Add {label.toLowerCase().replace(/s$/, "")}
    </button>}
  </fieldset>;
}

export function ProfileMusic({ taste, prompts }: { taste: MusicTaste; prompts?: Record<string, string> }) {
  const groups = [
    ["Favourite artists", taste.artists], ["Favourite genres", taste.genres],
    ["Favourite songs", (taste.songs ?? []).map(row => row.title + " · " + row.artist)],
    ["Favourite albums", (taste.albums ?? []).map(row => row.title + " · " + row.artist)],
    ["Concert memories", taste.concerts ?? []],
  ] as const;
  const any = groups.some(([, values]) => values.length > 0) || taste.anthem || taste.current || taste.prompts?.length;
  if (!any) return null;
  return <div className="experience-profile-music">
    {taste.anthem && <p><strong>Anthem</strong> {taste.anthem}</p>}
    {taste.current && <p><strong>Currently listening to</strong> {taste.current.title} · {taste.current.artist}</p>}
    {groups.map(([label, values]) => values.length > 0 && <p key={label}><strong>{label}</strong> {values.join(" · ")}</p>)}
    {taste.prompts?.map(prompt => <p key={prompt.key}><strong>{prompts?.[prompt.key] ?? prompt.question ?? "Music prompt"}</strong> {prompt.answer}</p>)}
  </div>;
}

export function MusicPreferences({ taste, prompts, close }: { taste: MusicTaste; prompts: Record<string, string>; close: () => void }) {
  const [draft, setDraft] = useState(taste);
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: () => apiFetch<Profile>("/api/v1/profile/me", {
      method: "PUT", body: JSON.stringify({ music_taste: draft }),
    }),
    onSuccess: profile => {
      client.setQueryData(["me"], profile);
      for (const key of ["discovery", "experiences", "matches"]) void client.invalidateQueries({ queryKey: [key] });
      close();
    },
  });
  function update<K extends keyof MusicTaste>(key: K, value: MusicTaste[K]) {
    setDraft({ ...draft, [key]: value });
  }
  const blankRecording = () => ({ title: "", artist: "" });
  function recording(row: Recording, change: (value: Recording) => void, label: string) {
    return <div className="experience-fields-pair">
      <label>{label} title<input value={row.title} required maxLength={100} onChange={event => change({ ...row, title: event.target.value })} /></label>
      <label>Artist<input value={row.artist} required maxLength={100} onChange={event => change({ ...row, artist: event.target.value })} /></label>
    </div>;
  }
  return <InteractionDialog title="My music preferences" className="experience-dialog" onClose={close} closeable={!save.isPending}>
    <form className="experience-fields" onSubmit={event => { event.preventDefault(); save.mutate(); }}>
      <label className="experience-check"><input type="checkbox" checked={draft.visible ?? true}
        onChange={event => update("visible", event.target.checked)} /> Share my music preferences with eligible people</label>
      <p className="experience-muted">You can keep your entries private and change their visibility anytime.</p>
      {(["artists", "genres", "concerts"] as const).map(field => <OrderedFields key={field}
        label={{ artists: "Favourite artists", genres: "Favourite genres", concerts: "Concert experiences" }[field]}
        values={draft[field] ?? []} limit={field === "concerts" ? 6 : 12} update={values => update(field, values)} blank={() => ""}
        render={(value, index, change) => <label>{field === "concerts" ? "Concert memory" : field === "artists" ? "Artist" : "Genre"} {index + 1}
          <input required value={value} maxLength={100} onChange={event => change(event.target.value)} /></label>} />)}
      <label>Profile anthem<input value={draft.anthem} maxLength={160} onChange={event => update("anthem", event.target.value)} /></label>
      {(["songs", "albums"] as const).map(field => <OrderedFields key={field} label={field === "songs" ? "Favourite songs" : "Favourite albums"}
        values={draft[field] ?? []} limit={12} blank={blankRecording} update={values => update(field, values)}
        render={(row, index, change) => recording(row, change, (field === "songs" ? "Song " : "Album ") + (index + 1))} />)}
      <section className="experience-fields"><h3>Currently listening to</h3>
        {draft.current ? <>
          {recording(draft.current, value => update("current", value), "Current track")}
          <button type="button" className="interaction-button" onClick={() => update("current", null)}>Remove current track</button>
        </> : <button type="button" className="interaction-button" onClick={() => update("current", blankRecording())}>Add current track</button>}
      </section>
      <OrderedFields label="Music prompts" values={draft.prompts ?? []} limit={Math.min(3, Object.keys(prompts).length)}
        blank={() => ({ key: Object.keys(prompts).find(key => !draft.prompts?.some(prompt => prompt.key === key)) ?? "", answer: "" })}
        update={items => update("prompts", items)} render={(row, _, change) => <div className="experience-fields">
          <label>Question<select value={row.key} required onChange={event => change({ ...row, key: event.target.value })}>
            {Object.entries(prompts).map(([key, prompt]) => <option key={key} value={key}
              disabled={key !== row.key && draft.prompts?.some(item => item.key === key)}>{prompt}</option>)}</select></label>
          <label>Prompt answer<textarea required rows={2} value={row.answer} maxLength={220}
            onChange={event => change({ ...row, answer: event.target.value })} /></label>
        </div>} />
      {save.error && <p className="experience-error" role="alert">{save.error.message}</p>}
      <footer className="experience-dialog-actions"><button className="interaction-button primary" disabled={save.isPending}>Save music preferences</button></footer>
    </form>
  </InteractionDialog>;
}
