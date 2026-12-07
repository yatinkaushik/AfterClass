import { useRef, useState } from "react";
import { ArrowDown, ArrowUp, Disc3, Flag, Plus, Trash2 } from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { InteractionDialog } from "@/components/InteractionDialog";
import { SafetyModal } from "@/components/SafetyModal";
import { apiFetch } from "@/lib/api";
import { useVisibleDeadline } from "@/hooks/useVisibleDeadline";
import { TrackDisplay, TrackFields } from "./MusicControls";
import { blankTrack, musicReactions, scopePath, useExperienceAction, type Playlist, type PlaylistCard, type Reaction } from "./data";

export function PlaylistTile({ row, open }: { row: PlaylistCard; open: () => void }) {
  return <button className="experience-cover" onClick={open}>
    <span className="experience-icon"><Disc3 size={24} aria-hidden="true" /></span>
    <span><strong>{row.title}</strong><small className="block experience-muted">{row.status === "archived" ? "Archived playlist" : "Shared playlist"}</small></span>
  </button>;
}

export function PlaylistForm({ match, current, close, created }: {
  match: number; current?: PlaylistCard; close: () => void; created?: (id: string) => void;
}) {
  const [title, setTitle] = useState(current?.title ?? "");
  const [description, setDescription] = useState(current?.description ?? "");
  const attempt = useRef<{ key: string; id: string }>(null);
  const action = useExperienceAction<PlaylistCard>();
  return <InteractionDialog title={current ? "Edit playlist" : "Create playlist"} className="experience-dialog"
    onClose={close} closeable={!action.isPending}>
    <form className="experience-fields" onSubmit={event => {
      event.preventDefault();
      const key = JSON.stringify([title, description]);
      if (attempt.current?.key !== key) attempt.current = { key, id: crypto.randomUUID() };
      action.mutate({ path: scopePath(match) + "/playlists" + (current ? "/" + current.id : ""),
        method: current ? "PATCH" : "POST",
        body: { title, description, ...(current ? { version: current.version } : { client_id: attempt.current.id }) },
      }, { onSuccess: row => { close(); if (!current) created?.(row.id); } });
    }}>
      <label>Playlist title<input maxLength={80} required value={title} onChange={event => setTitle(event.target.value)} /></label>
      <label>Description (optional)<textarea maxLength={280} rows={3} value={description} onChange={event => setDescription(event.target.value)} /></label>
      {action.error && <p role="alert" className="experience-error">{action.error.message}</p>}
      <button className="interaction-button primary" disabled={action.isPending || !title.trim()}>
        {current ? "Save playlist" : "Create shared playlist"}
      </button>
    </form>
  </InteractionDialog>;
}

export function PlaylistDialog({ match, id, partner, peer, close }: {
  match: number; id: string; partner: string; peer: number; close: () => void;
}) {
  const path = scopePath(match) + "/playlists/" + id;
  const client = useQueryClient();
  const details = useQuery({ queryKey: ["experiences", match, "playlist", id],
    queryFn: ({ signal }) => apiFetch<Playlist>(path, { signal }), retry: false, gcTime: 0 });
  const action = useExperienceAction();
  const [add, setAdd] = useState(false);
  const [edit, setEdit] = useState(false);
  const [track, setTrack] = useState(blankTrack);
  const [remove, setRemove] = useState<string>();
  const [report, setReport] = useState<string>();
  const [transition, setTransition] = useState<"archive" | "restore" | "leave" | "delete">();
  const [shared, setShared] = useState(false);
  const sendId = useRef<string>(null);
  const attempt = useRef<{ key: string; id: string }>(null);
  const now = useVisibleDeadline([details.data?.expires_at],
    () => void client.resetQueries({ queryKey: ["experiences", match] }));
  const row = !details.isError && details.data && Date.parse(details.data.expires_at) > now ? details.data : undefined;
  function move(from: number, to: number, revision: number, ids: string[]) {
    [ids[from], ids[to]] = [ids[to], ids[from]];
    action.mutate({ path: path + "/order", method: "PUT", body: { version: revision, ids } });
  }
  return <InteractionDialog title={row?.title ?? "Shared playlist"} className="experience-dialog" onClose={close} closeable={!action.isPending}>
    {details.isPending && <p role="status">Loading playlist…</p>}
    {!details.isPending && !row && <div className="experience-stack">
      <p role="alert">Playlist unavailable.</p>
      <button className="interaction-button" onClick={() => void details.refetch()}>Try again</button>
    </div>}
    {row && <>
      <div className="experience-cover"><span className="experience-icon"><Disc3 size={24} aria-hidden="true" /></span>
        <div><strong>{row.status === "archived" ? "Archived playlist" : "Shared playlist"}</strong><p>{row.description}</p></div>
      </div>
      <div className="experience-actions">
        {row.status === "active" ? <>
          <button className="interaction-button primary" onClick={() => setAdd(!add)}><Plus size={16} /> Add a track</button>
          <button className="interaction-button" onClick={() => setEdit(true)}>Edit playlist</button>
        </> : <button className="interaction-button" onClick={() => setTransition("restore")}>Restore playlist</button>}
        <button className="interaction-button" disabled={shared || action.isPending} onClick={() => {
          sendId.current ??= crypto.randomUUID();
          action.mutate({ path: "/api/v1/matches/" + match + "/messages", method: "POST",
            body: { client_id: sendId.current, content: "Shared music", music: { playlist_id: id } } },
          { onSuccess: () => setShared(true) });
        }}>{shared ? "Shared in chat" : "Share playlist in chat"}</button>
      </div>
      {add && <form className="experience-card experience-fields" onSubmit={event => {
        event.preventDefault();
        const key = JSON.stringify(track);
        if (attempt.current?.key !== key) attempt.current = { key, id: crypto.randomUUID() };
        action.mutate({ path: path + "/tracks", method: "POST", body: { track, client_id: attempt.current.id } }, {
          onSuccess: () => { setTrack(blankTrack()); attempt.current = null; setAdd(false); },
        });
      }}>
        <TrackFields track={track} onChange={setTrack} />
        <button className="interaction-button primary" disabled={action.isPending}>Add to this playlist</button>
      </form>}
      {action.error && <p role="alert" className="experience-error">{action.error.message}</p>}
      {!row.tracks.length && <p className="experience-muted">Choose a first track to start the playlist together.</p>}
      <ol className="experience-list" aria-label="Playlist tracks">
        {row.tracks.map((item, index) => <li key={item.id}>
          <TrackDisplay track={item} />
          <p className="experience-muted">Added by {item.mine ? "you" : item.author}
            {item.partner_reaction && " · " + partner + " reacted: " + musicReactions[item.partner_reaction]}</p>
          <div className="experience-actions">
            {row.status === "active" && <>
              <button className="interaction-button" aria-label={"Move " + item.track + " up"} disabled={index === 0 || action.isPending}
                onClick={() => move(index, index - 1, row.version, row.tracks.map(track => track.id))}><ArrowUp size={16} /></button>
              <button className="interaction-button" aria-label={"Move " + item.track + " down"} disabled={index === row.tracks.length - 1 || action.isPending}
                onClick={() => move(index, index + 1, row.version, row.tracks.map(track => track.id))}><ArrowDown size={16} /></button>
              {(Object.keys(musicReactions) as Reaction[]).map(value => <button className="interaction-button" key={value}
                disabled={action.isPending} aria-pressed={item.my_reaction === value}
                onClick={() => action.mutate({ path: path + "/tracks/" + item.id + "/reaction", method: "PUT",
                  body: { value: item.my_reaction === value ? null : value } })}>{musicReactions[value]}</button>)}
              {item.mine && <button className="interaction-button" aria-label={"Remove " + item.track} onClick={() => setRemove(item.id)}>
                <Trash2 size={16} aria-hidden="true" /></button>}
            </>}
            {!item.mine && <button className="interaction-button" onClick={() => setReport(item.id)}><Flag size={15} /> Report track</button>}
          </div>
          {remove === item.id && <div className="experience-actions">
            <button className="interaction-button" onClick={() => setRemove(undefined)}>Keep track</button>
            <button className="interaction-button primary" disabled={action.isPending}
              onClick={() => action.mutate({ path: path + "/tracks/" + item.id, method: "DELETE" }, { onSuccess: () => setRemove(undefined) })}>
              Confirm remove</button>
          </div>}
        </li>)}
      </ol>
      <div className="experience-actions">
        {row.status === "active" && <button className="interaction-button" onClick={() => setTransition("archive")}>Archive playlist</button>}
        <button className="interaction-button" onClick={() => setTransition("leave")}>Leave playlist</button>
        {row.can_delete && <button className="interaction-button" onClick={() => setTransition("delete")}>Delete playlist</button>}
      </div>
      {transition && <section className="experience-card">
        <p>{transition === "leave" ? "Leaving closes shared access for both participants. Each person keeps access to their own retained contributions through account export."
          : transition === "delete" ? "Delete this playlist and your tracks?" : transition === "archive"
            ? "Archive this playlist? Both participants can still browse its tracks." : "Restore this playlist for editing?"}</p>
        <div className="experience-actions">
          <button className="interaction-button" onClick={() => setTransition(undefined)}>Go back</button>
          <button className="interaction-button primary" disabled={action.isPending} onClick={() =>
            action.mutate({ path: path + "/state", method: "POST", body: { action: transition, version: row.version } }, {
              onSuccess: () => { if (transition === "leave" || transition === "delete") close(); else setTransition(undefined); },
            })}>Confirm {transition}</button>
        </div>
      </section>}
      {edit && <PlaylistForm match={match} current={row} close={() => setEdit(false)} />}
      {report && <SafetyModal targetName={partner} targetUserId={peer} reportTitle="Report a playlist track"
        reportPath={path + "/tracks/" + report + "/report"} onClose={() => setReport(undefined)} />}
    </>}
  </InteractionDialog>;
}
