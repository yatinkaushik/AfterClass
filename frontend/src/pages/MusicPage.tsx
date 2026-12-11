import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Disc3, Plus } from "lucide-react";
import { GamesHub } from "@/components/games/GamesHub";
import { ExperienceFrame, MatchPicker, useExperienceMatches } from "@/components/experiences/ExperienceFrame";
import { MusicPreferences, ProfileMusic } from "@/components/experiences/MusicPreferences";
import { PlaylistDialog, PlaylistForm, PlaylistTile } from "@/components/experiences/Playlists";
import { experiences, useMusicScope, type Library } from "@/components/experiences/data";
import { useVisibleDeadline } from "@/hooks/useVisibleDeadline";
import { apiFetch } from "@/lib/api";
import { useFeatures } from "@/lib/features";
import type { Profile } from "@/types/api";

const labels: Record<string, string> = { artists: "Artist", genres: "Genre", tracks: "Track", albums: "Album",
  legacy: "Anthem", experiences: "Music interest" };

export function MusicPage() {
  const flags = useFeatures();
  const client = useQueryClient();
  const [params, setParams] = useSearchParams();
  const match = Number(params.get("match")) || undefined;
  const playlist = params.get("playlist");
  const aux = params.get("aux");
  const matches = useExperienceMatches(match);
  const peer = matches.data?.find(row => row.id === match);
  const music = useMusicScope(peer?.id);
  const profile = useQuery({ queryKey: ["me"], queryFn: () => apiFetch<Profile>("/api/v1/profile/me") });
  const library = useQuery({ queryKey: ["experiences", "library"], queryFn: ({ signal }) => apiFetch<Library>(experiences + "/library", { signal }) });
  const [edit, setEdit] = useState(false);
  const [create, setCreate] = useState(false);
  const [start, setStart] = useState(false);
  const now = useVisibleDeadline(music.data?.playlists.map(row => row.expires_at) ?? [],
    () => void client.resetQueries({ queryKey: ["experiences", peer?.id, "music"] }));
  const lists = !music.isError ? music.data?.playlists.filter(row => Date.parse(row.expires_at) > now) ?? [] : [];
  function open(changes?: Record<string, string>) {
    setParams(match ? { match: String(match), ...changes } : {}, { replace: true });
  }
  return <ExperienceFrame title="Music after class" intro="Swap songs, find a shared favourite, or start a playlist together.">
    {(flags.same_frequency || flags.campus_moments || flags.daily_question) && <nav className="experience-actions" aria-label="Music discovery">
      {flags.same_frequency && <Link to="/discover?collection=same-frequency" className="interaction-button">Same Frequency</Link>}
      {flags.campus_moments && <Link to="/moments?category=Music" className="interaction-button">Music Moments</Link>}
      {flags.daily_question && <Link to="/daily-question" className="interaction-button">Daily Question</Link>}
    </nav>}
    <section className="experience-card">
      <div className="experience-actions justify-between">
        <h2>My music</h2>
        <button className="interaction-button" disabled={!profile.data || !library.data} onClick={() => setEdit(true)}>Edit music preferences</button>
      </div>
      {profile.isPending && <p role="status">Loading music preferences…</p>}
      {(profile.isError || library.isError) && <button className="interaction-button" onClick={() => {
        void profile.refetch(); void library.refetch();
      }}>Retry loading music</button>}
      {profile.data?.music_taste.visible === false && <p className="experience-muted">Your music preferences are private.</p>}
      {profile.data?.music_taste && <ProfileMusic taste={profile.data.music_taste} prompts={library.data?.music_prompts} />}
      {profile.data && !profile.data.music_taste.artists.length && !profile.data.music_taste.genres.length &&
        !profile.data.music_taste.anthem && !profile.data.music_taste.songs?.length &&
        <p className="experience-muted">Add a favourite artist or song whenever you’d like.</p>}
    </section>
    <MatchPicker match={match} data={matches} setMatch={id => setParams(id ? { match: String(id) } : {}, { replace: true })} />
    {match && !peer && matches.isSuccess && <p role="status" className="experience-muted">This conversation is unavailable.</p>}
    {peer && <>
      {music.isPending && <p role="status">Loading shared music…</p>}
      {music.isError && <div><p role="alert">Couldn’t load shared music.</p>
        <button className="interaction-button" onClick={() => void music.refetch()}>Retry shared music</button></div>}
      {music.data && !music.isError && <div className="experience-grid">
        <section className="experience-card">
          <h2>Shared music</h2>
          {music.data.shared.length ? <ul className="experience-list">{music.data.shared.map(({ kind, label }) =>
            <li key={kind + ":" + label}><small className="experience-muted">{labels[kind] ?? "Shared preference"}</small><strong>{label}</strong></li>)}</ul>
            : <p className="experience-muted">Trade a recommendation to start getting to know each other’s taste.</p>}
          <Link className="experience-link" to={"/chat/" + peer.id}
            state={{ engagementDraft: music.data.starter }}>Use a music conversation starter</Link>
        </section>
        {flags.pass_the_aux && <section className="experience-card">
          <h2>Pass the Aux</h2>
          <p>Pick tracks for the same themes and reveal each round together.</p>
          <button className="interaction-button primary" onClick={() => setStart(true)}><Disc3 size={18} /> Open Pass the Aux</button>
        </section>}
      </div>}
      {flags.playlists && music.data && !music.isError && <section className="experience-card">
        <div className="experience-actions justify-between"><h2>Shared playlists</h2>
          <button className="interaction-button primary" disabled={lists.filter(row => row.status === "active").length >= music.data.playlist_limit}
            onClick={() => setCreate(true)}><Plus size={17} /> New playlist</button>
        </div>
        <p className="experience-muted">Both of you can add tracks and change the order. Each person controls removal of their contributions.</p>
        {!lists.length && <p>Make a playlist for a walk, a study break, or a theme you pick together.</p>}
        <div className="experience-grid">{lists.map(row => <PlaylistTile key={row.id} row={row} open={() => open({ playlist: row.id })} />)}</div>
      </section>}
      {flags.playlists && playlist && /^[a-f0-9]{32}$/.test(playlist) && <PlaylistDialog key={playlist} id={playlist} match={peer.id}
        partner={peer.other_user.display_name} peer={peer.other_user.user_id} close={() => open()} />}
      {flags.playlists && create && <PlaylistForm match={peer.id} close={() => setCreate(false)} created={id => open({ playlist: id })} />}
      {flags.pass_the_aux && (start || aux && /^[a-f0-9]{32}$/.test(aux)) && <GamesHub scope="match" conversationId={peer.id} onlyKind="aux"
        initialGame={aux ?? undefined} partner={peer.other_user.display_name} partnerId={peer.other_user.user_id}
        onClose={() => { setStart(false); open(); }} />}
    </>}
    {edit && profile.data && library.data && <MusicPreferences taste={profile.data.music_taste} prompts={library.data.music_prompts} close={() => setEdit(false)} />}
  </ExperienceFrame>;
}
