import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { InteractionDialog } from "@/components/InteractionDialog";
import { apiFetch } from "@/lib/api";
import { scopePath, useExperienceAction } from "./data";

type Notes = { occurred: boolean | null; enjoyed: boolean | null; again: boolean | null; share_interest: boolean; note: string };
type View = { revision: number; own: Notes | null; mutual_interest: boolean };
const blank: Notes = { occurred: null, enjoyed: null, again: null, share_interest: false, note: "" };

function ReflectionForm({ view, path }: { view: View; path: string }) {
  const [note, setNote] = useState(view.own ?? blank);
  const save = useExperienceAction<View>();
  const [removing, setRemoving] = useState(false);
  return <form className="experience-fields" onSubmit={event => {
    event.preventDefault();
    save.mutate({ path, method: "PUT", body: { ...note, revision: view.revision } });
  }}>
    <p>Your answers and notes are private. Shared interest appears only if both of you choose to share it.</p>
    {view.mutual_interest && <p role="status"><strong>You both shared interest in meeting again.</strong></p>}
    {(["occurred", "enjoyed", "again"] as const).map(key => <label key={key}>
      {{ occurred: "Did the activity take place?", enjoyed: "Did you enjoy it?", again: "Would you like to meet again?" }[key]}
      <select value={note[key] === null ? "" : String(note[key])} onChange={event => {
        const value = event.target.value === "" ? null : event.target.value === "true";
        setNote({ ...note, [key]: value, share_interest: key !== "enjoyed" && value !== true ? false : note.share_interest });
      }}><option value="">Leave unanswered</option><option value="true">Yes</option><option value="false">No</option></select>
    </label>)}
    {note.occurred === true && note.again === true && <label className="experience-check"><input type="checkbox" checked={note.share_interest}
      onChange={event => setNote({ ...note, share_interest: event.target.checked })} /> Share my interest if it’s mutual</label>}
    <label>Private notes<textarea rows={4} maxLength={600} value={note.note}
      onChange={event => setNote({ ...note, note: event.target.value })} /></label>
    {save.error && <p className="experience-error" role="alert">{save.error.message}</p>}
    {save.isSuccess && <p role="status">Reflection saved.</p>}
    <div className="experience-actions">
      <button className="interaction-button primary" disabled={save.isPending}>Save private reflection</button>
      {view.own && <button type="button" className="interaction-button" onClick={() => setRemoving(true)}>Delete reflection</button>}
    </div>
    {removing && <div className="experience-actions">
      <button type="button" className="interaction-button" onClick={() => setRemoving(false)}>Keep reflection</button>
      <button type="button" className="interaction-button primary" disabled={save.isPending} onClick={() => {
        save.mutate({ path, method: "DELETE" }, { onSuccess: () => { setNote(blank); setRemoving(false); save.reset(); } });
      }}>Confirm deletion</button>
    </div>}
  </form>;
}

export function ReflectionDialog({ match, game, close }: { match: number; game: string; close: () => void }) {
  const path = scopePath(match) + "/plans/" + game + "/reflection";
  const query = useQuery({ queryKey: ["experiences", match, "reflection", game],
    queryFn: ({ signal }) => apiFetch<View>(path, { signal }), retry: false, gcTime: 0 });
  return <InteractionDialog title="After the date" className="experience-dialog" onClose={close}>
    {query.isPending && <p role="status">Opening your reflection…</p>}
    {query.isError && <div className="experience-stack"><p role="alert">This reflection is unavailable.</p>
      <button className="interaction-button" onClick={() => void query.refetch()}>Try again</button></div>}
    {!query.isError && query.data && <ReflectionForm key={query.data.revision} view={query.data} path={path} />}
  </InteractionDialog>;
}
