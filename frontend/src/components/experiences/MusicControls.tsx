import { useRef, useState } from "react";
import { Disc3, ExternalLink, ListMusic, Music2, Plus } from "lucide-react";
import { Link } from "react-router-dom";
import { InteractionDialog } from "@/components/InteractionDialog";
import { useVisibleDeadline } from "@/hooks/useVisibleDeadline";
import { blankTrack, scopePath, useExperienceAction, useMusicScope, type MusicAttachment, type Track, type TrackSource } from "./data";
import "@/styles/experiences.css";

export function TrackFields({ track, onChange }: { track: Track; onChange: (track: Track) => void }) {
  function field(key: keyof Track, label: string, max: number, required = false) {
    return <label>{label}<input type={key === "link" ? "url" : "text"} value={track[key]} maxLength={max} required={required}
      onChange={event => onChange({ ...track, [key]: event.target.value })} /></label>;
  }
  return <div className="experience-fields">
    <div className="experience-fields-pair">{field("track", "Track title", 100, true)}{field("artist", "Artist", 100, true)}</div>
    <details><summary>Album, edition, or link</summary>
      <div className="experience-fields">
        {field("album", "Album", 100)}{field("edition", "Edition", 72)}
        {field("link", "Music link", 500)}
      </div>
    </details>
    <label>Note (optional)<textarea rows={2} maxLength={240} value={track.note}
      onChange={event => onChange({ ...track, note: event.target.value })} /></label>
  </div>;
}

export function TrackDisplay({ track }: { track: Track }) {
  return <div className="experience-track-body">
    <div className="experience-track-title">
      <span className="experience-icon"><Music2 size={18} aria-hidden="true" /></span>
      <div><strong>{track.track}</strong><p>{[track.artist, track.album, track.edition].filter(Boolean).join(" · ")}</p></div>
    </div>
    {track.note && <p className="experience-note">{track.note}</p>}
    {track.link && <a className="interaction-button" href={track.link} target="_blank" rel="noopener noreferrer">
      Open track <ExternalLink size={15} aria-hidden="true" /><span className="sr-only"> (new tab)</span>
    </a>}
  </div>;
}

export function ShareMusicDialog({ match, campus, onClose }: { match?: number; campus?: string; onClose: () => void }) {
  const scope = useMusicScope(match);
  const action = useExperienceAction();
  const [track, setTrack] = useState(blankTrack);
  const [note, setNote] = useState("");
  const [playlist, setPlaylist] = useState("");
  const [mode, setMode] = useState<"track" | "playlist">("track");
  const attempt = useRef<{ key: string; id: string }>(null);
  const path = match ? "/api/v1/matches/" + match + "/messages" : "/api/v1/campus-hub/conversations/" + campus + "/messages";
  return <InteractionDialog title="Share music" className="experience-dialog" onClose={onClose} closeable={!action.isPending}>
    {match && Boolean(scope.data?.playlists.length) && <div className="experience-actions">
      <button type="button" className="interaction-button" aria-pressed={mode === "track"} onClick={() => setMode("track")}>One track</button>
      <button type="button" className="interaction-button" aria-pressed={mode === "playlist"} onClick={() => setMode("playlist")}>A shared playlist</button>
    </div>}
    <form className="experience-fields" onSubmit={event => {
      event.preventDefault();
      if (action.isPending) return;
      const body = { content: note.trim() || "Shared music", music: mode === "playlist" ? { playlist_id: playlist } : { track } };
      const key = JSON.stringify(body);
      if (attempt.current?.key !== key) attempt.current = { key, id: crypto.randomUUID() };
      action.mutate({ path, method: "POST", body: { ...body, client_id: attempt.current.id } }, { onSuccess: onClose });
    }}>
      {mode === "track" ? <TrackFields track={track} onChange={setTrack} />
        : <label>Playlist<select value={playlist} required onChange={event => setPlaylist(event.target.value)}>
          <option value="">Choose a shared playlist</option>
          {scope.data?.playlists.map(row => <option value={row.id} key={row.id}>{row.title}</option>)}
        </select></label>}
      <label>Message (optional)<input value={note} maxLength={280} onChange={event => setNote(event.target.value)} /></label>
      {action.error && <p className="experience-error" role="alert">{action.error.message}</p>}
      <button className="interaction-button primary" disabled={action.isPending}>Send music</button>
    </form>
  </InteractionDialog>;
}

export function AddTrackDialog({ match, source, close }: { match: number; source: TrackSource; close: () => void }) {
  const music = useMusicScope(match);
  const [selection, setSelection] = useState("");
  const attempt = useRef<{ playlist: string; id: string }>(null);
  const add = useExperienceAction();
  const active = music.data?.playlists.filter(row => row.status === "active") ?? [];
  return <InteractionDialog title="Add track to a shared playlist" className="experience-dialog" onClose={close} closeable={!add.isPending}>
    {music.isPending && <p role="status">Loading playlists…</p>}
    {music.isError && <button className="interaction-button" onClick={() => void music.refetch()}>Retry loading playlists</button>}
    {music.isSuccess && !active.length && <p><Link to={"/music?match=" + match} className="experience-link">Create a shared playlist first</Link></p>}
    {active.length > 0 && <form className="experience-fields" onSubmit={event => {
      event.preventDefault();
      if (!selection) return;
      if (attempt.current?.playlist !== selection) attempt.current = { playlist: selection, id: crypto.randomUUID() };
      add.mutate({ path: scopePath(match) + "/playlists/" + selection + "/tracks", method: "POST",
        body: { ...source, client_id: attempt.current.id } }, { onSuccess: close });
    }}>
      <label>Playlist<select value={selection} required onChange={event => setSelection(event.target.value)}>
        <option value="">Choose a playlist</option>{active.map(row => <option key={row.id} value={row.id}>{row.title}</option>)}
      </select></label>
      {add.error && <p role="alert" className="experience-error">{add.error.message}</p>}
      <button className="interaction-button primary" disabled={add.isPending}><Plus size={16} aria-hidden="true" /> Add track</button>
    </form>}
  </InteractionDialog>;
}

import { useFeatures } from "@/lib/features";

export function MusicCard({ music, match, messageId }: { music: MusicAttachment; match?: number; messageId?: number }) {
  const flags = useFeatures();
  const [add, setAdd] = useState(false);
  const now = useVisibleDeadline([music.expires_at]);
  if (!flags.music_chemistry || music.kind === "playlist" && !flags.playlists
      || music.kind === "aux" && !flags.pass_the_aux || music.kind === "unavailable"
      || music.expires_at && Date.parse(music.expires_at) <= now) {
    return <p className="experience-attachment">Music unavailable</p>;
  }
  return <div className="experience-attachment">
    {music.kind === "track" ? <TrackDisplay track={music.track} />
      : music.kind === "playlist" ? <Link className="interaction-button" to={"/music?match=" + match + "&playlist=" + music.id}>
        <ListMusic size={17} aria-hidden="true" /> {music.title}
      </Link> : <Link to={"/music?match=" + match + "&aux=" + music.id} className="interaction-button">
        <Disc3 size={17} aria-hidden="true" /> Pass the Aux picks
      </Link>}
    {flags.playlists && music.kind === "track" && match && messageId && <button type="button" className="interaction-button" onClick={() => setAdd(true)}>Add to playlist</button>}
    {flags.playlists && add && match && messageId && <AddTrackDialog match={match} source={{ message_id: messageId }} close={() => setAdd(false)} />}
  </div>;
}
