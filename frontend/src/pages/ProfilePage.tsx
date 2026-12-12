import { useRef, useState, type ChangeEvent, type FormEvent, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, ChevronLeft, ChevronRight, Eye, ShieldCheck } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { BrandMark } from "@/components/BrandMark";
import { InteractionDialog } from "@/components/InteractionDialog";
import { intentLabels, ProfileDetails } from "@/components/ProfileDetails";
import { PromptFields, readPrompts } from "@/components/PromptFields";
import { PhotoStoryEditor, PollEditor, ProfileSuggestions } from "@/components/ProfileStories";
import { DiscoveryPreferenceEditor } from "@/components/DiscoveryPreferences";
import { VoiceEditor } from "@/components/ProfileVoice";
import { ProfileMusic } from "@/components/experiences/MusicPreferences";
import { useFeatures } from "@/lib/features";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { DiscoveryCard, MatchUserPreview, PhotoVerification, Profile } from "@/types/api";
import "@/styles/profile.css";

const root = "/api/v1/profile";
const imageFormats = "image/jpeg,image/png,image/webp";
const genders = [["all", "Everyone"], ["woman", "Women"], ["man", "Men"], ["non_binary", "Nonbinary students"]];
const traits = {
  social_energy: "Social energy", spontaneity: "Spontaneity", night_owl: "Night owl",
  deep_talk: "Deep conversations", adventure: "Adventure",
};
const privacyGroups = [
  { title: "Discovery visibility", controls: [
    ["is_paused", "Pause Discovery", "Hide your profile and photos from other students. Existing chats stay available."],
    ["is_incognito", "Incognito Discovery", "Your profile is visible to eligible students you like. Blind Match closes when you turn this on."],
    ["show_department", "Show my department", "Include your department in the profile other students see."],
    ["hide_graduation_year", "Hide my graduation year", "Keep your graduation year off your public profile."],
  ] },
  { title: "Conversation and matching", controls: [
    ["secret_crush_opt_in", "Allow Secret Crush", "Allow a reveal when both eligible students have saved each other."],
    ["blind_match_opt_in", "Allow Blind Match", "Enable anonymous matchmaking. You still choose when to join the queue."],
    ["show_read_receipts", "Share chat read receipts", "Both people must allow receipts before a new read is shared."],
  ] },
] as const;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <section className="profile-panel"><h2>{title}</h2>{children}</section>;
}

function csv(value: FormDataEntryValue | null, limit: number) {
  return String(value ?? "").split(",").map((part) => part.trim()).filter(Boolean).slice(0, limit);
}

function EditForm({ profile, onSave, busy }: {
  profile: Profile; onSave: (fields: Partial<Profile>) => void; busy: boolean;
}) {
  const flags = useFeatures();
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const string = (key: string) => String(values.get(key) ?? "").trim();
    const personality = { ...profile.personality };
    for (const key of Object.keys(traits) as (keyof Profile["personality"])[]) {
      personality[key] = Number(values.get(key));
    }
    onSave({
      display_name: string("name"), pronouns: string("pronouns"), department: string("department"),
      degree_level: string("degree"), graduation_year: Number(values.get("year")), bio: string("bio"),
      intent: string("intent") as Profile["intent"], interests: csv(values.get("interests"), 12),
      prompts: readPrompts(values), personality,
      ...(flags.music_chemistry ? { music_taste: {
        artists: csv(values.get("artists"), 12), genres: csv(values.get("genres"), 12), anthem: string("anthem"),
      } } : {}),
    });
  }
  return <form className="profile-form" onSubmit={save}>
    <div className="profile-fields">
      <label>Display name<input name="name" defaultValue={profile.display_name} required minLength={2} maxLength={80} /></label>
      <label>Pronouns<input name="pronouns" defaultValue={profile.pronouns ?? ""} maxLength={32} /></label>
      <label>Department<input name="department" defaultValue={profile.department} required maxLength={80} /></label>
      <label>Degree<input name="degree" defaultValue={profile.degree_level} required maxLength={48} /></label>
      <label>Graduation year<input name="year" type="number" min={2024} max={2035} defaultValue={profile.graduation_year} required /></label>
      <label>Looking for<select name="intent" defaultValue={profile.intent}>
        {Object.entries(intentLabels).map(([key, title]) => <option value={key} key={key}>{title}</option>)}
      </select></label>
    </div>
    <label>Bio<textarea name="bio" rows={4} maxLength={500} defaultValue={profile.bio} /></label>
    <label>Interests (comma separated)<input name="interests" defaultValue={profile.interests.join(", ")} /></label>
    <details><summary>Personality prompts</summary>
      <PromptFields initial={profile.prompts} />
    </details>
    {flags.music_chemistry && <details><summary>Music</summary><div className="profile-fields">
      <label>Artists (comma separated)<input name="artists" defaultValue={profile.music_taste.artists.join(", ")} /></label>
      <label>Genres (comma separated)<input name="genres" defaultValue={profile.music_taste.genres.join(", ")} /></label>
      <label>Favourite track<input name="anthem" defaultValue={profile.music_taste.anthem} maxLength={120} /></label>
    </div></details>}
    <details><summary>Compatibility traits</summary>
      {Object.entries(traits).map(([key, label]) => <label className="profile-range" key={key}>{label}
        <input type="range" min={1} max={5} name={key} defaultValue={profile.personality[key as keyof Profile["personality"]]} />
      </label>)}
    </details>
    <button className="interaction-button primary" disabled={busy}>{busy ? "Saving…" : "Save profile"}</button>
  </form>;
}

function VerificationPanel({ busy, upload }: { busy: boolean; upload: (event: ChangeEvent<HTMLInputElement>) => void }) {
  const query = useQuery({ queryKey: ["photo-verification"], queryFn: () => apiFetch<PhotoVerification>(root + "/photo-verification") });
  const review = query.data;
  return <Section title="Photo verification">
    <p>A campus moderator compares a private pose photo with your profile picture to check that they look like the same person.</p>
    {query.isPending && <p role="status">Loading verification…</p>}
    {query.isError && <button className="interaction-button" onClick={() => void query.refetch()}>Retry verification status</button>}
    {review && <div className="profile-stack">
      <strong>{({ not_submitted: "Ready to submit", pending: "Pending review", approved: "Approved", rejected: "Photo check rejected" })[review.status]}</strong>
      {review.status === "pending" && <>
        <p>Only you and authorized campus moderators can view the evidence while it is under review.</p>
        {review.image_url && <img className="profile-evidence" src={review.image_url} alt="Your pending verification photo" />}
      </>}
      {review.status === "rejected" && review.reviewer_notes && <p>{review.reviewer_notes}</p>}
      {(review.status === "not_submitted" || review.status === "rejected") && <>
        <p>{review.pose_prompt}</p>
        <label className="profile-upload interaction-button">
          <Camera size={17} aria-hidden="true" /> {review.status === "rejected" ? "Resubmit verification photo" : "Submit verification photo"}
          <input type="file" aria-label="Verification photo" accept={imageFormats} disabled={busy} onChange={upload} />
        </label>
      </>}
    </div>}
  </Section>;
}

export function ProfilePage() {
  const flags = useFeatures();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["me"], queryFn: () => apiFetch<Profile>(root + "/me") });
  const profile = query.data;
  const [params, setParams] = useSearchParams();
  const mode = params.get("section") === "privacy" ? "privacy" : "profile";
  function setMode(next: typeof mode) {
    if (next === mode) return;
    setParams((previous) => {
      const updated = new URLSearchParams(previous);
      if (next === "privacy") updated.set("section", "privacy");
      else updated.delete("section");
      return updated;
    });
  }
  const [index, setIndex] = useState(0);
  const [panel, setPanel] = useState<"edit" | "preview" | "remove" | "delete" | "signout">();
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const blocks = useQuery({
    queryKey: ["blocked-users"], enabled: mode === "privacy",
    queryFn: () => apiFetch<MatchUserPreview[]>("/api/v1/safety/blocks"),
  });
  const preview = useQuery({
    queryKey: ["profile-preview", profile?.user_id], enabled: panel === "preview" && !!profile?.user_id,
    queryFn: () => apiFetch<DiscoveryCard>(root + "/card/" + profile!.user_id),
  });

  async function run(action: () => Promise<void>, success: string, close = false) {
    if (pending.current) return false;
    pending.current = true;
    setBusy(true);
    setError("");
    setStatus("");
    try {
      await action();
      setStatus(success);
      if (close) setPanel(undefined);
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Try again.");
      return false;
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  async function update(path: string, method: string, body?: object) {
    const updated = await apiFetch<Profile>(root + path, {
      method,
      headers: body instanceof Blob ? { "Content-Type": body.type } : undefined,
      body: body instanceof Blob || body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
    });
    client.setQueryData(["me"], updated);
    await Promise.all(["profile-preview", "discovery", "weekly-pick", "photo-verification", "blind-match", "likes", "matches", "activities", "secret-crush"]
      .map((key) => client.invalidateQueries({ queryKey: [key] })));
    return updated;
  }

  function show(next: typeof panel) {
    setError("");
    setPanel(next);
  }

  if (!profile) return query.isError
    ? <div className="profile-panel"><p role="alert">Couldn’t load your profile.</p><button onClick={() => void query.refetch()}>Try again</button></div>
    : <p role="status">Loading your profile…</p>;

  const position = Math.min(index, Math.max(profile.photos.length - 1, 0));
  const photo = profile.photos[position];
  const complete = [profile.photos.length, profile.bio.trim(), profile.prompts.length, profile.interests.length, profile.department.trim()].filter(Boolean).length;
  function upload(event: ChangeEvent<HTMLInputElement>, type: "add" | "replace" | "verify") {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = "";
    if (!file) return;
    const body = new FormData();
    body.set("file", file);
    void run(async () => {
      if (type === "verify") {
        await apiFetch(root + "/photo-verification", { method: "POST", body });
        await client.invalidateQueries({ queryKey: ["photo-verification"] });
      } else {
        const result = await update(type === "add" ? "/photos" : "/photos/" + photo.id, type === "add" ? "POST" : "PUT", body);
        if (type === "add") setIndex(result.photos.length - 1);
      }
    }, type === "verify" ? "Verification photo submitted." : type === "add" ? "Photo added." : "Photo replaced.");
  }

  function reorder(move: number) {
    const target = position + move;
    const ids = profile!.photos.map(({ id }) => id);
    [ids[position], ids[target]] = [ids[target], ids[position]];
    void run(async () => {
      await update("/photos/order", "PUT", { photo_ids: ids });
      setIndex(target);
    }, "Photo order saved.");
  }

  async function exportData() {
    const data = await apiFetch(root + "/export");
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const download = document.createElement("a");
    download.href = url;
    download.download = "afterclass-profile-export.json";
    download.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <div className="own-profile">
    <header className="profile-heading"><BrandMark /><h1>Your profile</h1></header>
    <nav className="profile-tabs" aria-label="Profile sections">
      <button className="interaction-button" aria-pressed={mode === "profile"} onClick={() => setMode("profile")}>Profile</button>
      <button className="interaction-button" aria-pressed={mode === "privacy"} onClick={() => setMode("privacy")}>Privacy &amp; safety</button>
      <button className="interaction-button profile-signout" onClick={() => show("signout")}>Sign out</button>
    </nav>
    <Link className="interaction-button" to="/notifications">Open notification centre</Link>
    {status && <p className="profile-notice" role="status">{status}</p>}
    {error && !panel && <p className="profile-error" role="alert">{error}</p>}
    {mode === "profile" ? <>
      <div className="profile-hero">
        <div className="profile-photo">
          {photo ? <img src={photo.url} alt={"Profile photo " + (position + 1)} /> : <p>Add a photo to make your profile feel like you.</p>}
          {profile.photos.length > 1 && <div className="profile-carousel">
            <button className="interaction-icon" aria-label="Previous photo" disabled={position === 0} onClick={() => setIndex(position - 1)}><ChevronLeft /></button>
            <span aria-live="polite">{position + 1} / {profile.photos.length}</span>
            <button className="interaction-icon" aria-label="Next photo" disabled={position >= profile.photos.length - 1} onClick={() => setIndex(position + 1)}><ChevronRight /></button>
          </div>}
        </div>
        <div className="profile-intro">
          <p className="profile-campus">{profile.campus.short_name}</p>
          <h2>{profile.display_name}, {profile.age}</h2>
          <p>{[profile.pronouns, profile.department, profile.degree_level, profile.graduation_year].filter(Boolean).join(" · ")}</p>
          <p>{intentLabels[profile.intent]}</p>
          {profile.photo_verified && <p className="profile-verified"><ShieldCheck size={18} /> Photo checked by campus moderation</p>}
          <div className="profile-progress"><label htmlFor="profile-completion">Profile completeness</label><span>{complete * 20}%</span>
            <progress id="profile-completion" value={complete} max={5} /></div>
          <div className="profile-actions">
            <button className="interaction-button primary" onClick={() => show("edit")}>Edit profile</button>
            <button className="interaction-button" onClick={() => show("preview")}><Eye size={17} aria-hidden="true" /> Preview</button>
          </div>
        </div>
      </div>
      <div className="profile-grid">
        <Section title="Photos">
          <p>{photo ? (position === 0 ? "Your cover photo" : "Photo " + (position + 1)) : "No profile photos yet"}</p>
          <div className="profile-actions">
            {profile.photos.length < 6 && <label className="profile-upload interaction-button">Add photo
              <input type="file" aria-label="Add photo" accept={imageFormats} disabled={busy} onChange={(e) => upload(e, "add")} />
            </label>}
            {photo && <>
              <label className="profile-upload interaction-button">Replace photo
                <input type="file" aria-label="Replace photo" accept={imageFormats} disabled={busy} onChange={(e) => upload(e, "replace")} />
              </label>
              <button className="interaction-button" disabled={busy} onClick={() => show("remove")}>Remove photo</button>
            </>}
          </div>
          {profile.photos.length > 1 && <div className="profile-actions">
            <button className="interaction-button" disabled={busy || !position} onClick={() => reorder(-1)}>Move earlier</button>
            <button className="interaction-button" disabled={busy || position === profile.photos.length - 1} onClick={() => reorder(1)}>Move later</button>
          </div>}
          {photo && <PhotoStoryEditor key={photo.id} photo={photo} busy={busy} onSave={(story) => void run(
            async () => { await update("/photos/" + photo.id + "/story", "PUT", story); }, "Photo story saved.",
          )} />}
        </Section>
        <Section title="About">
          <p>{profile.bio || "Add a bio to introduce yourself."}</p>
          {!!profile.interests.length && <ul className="profile-tags" aria-label="Interests">
            {profile.interests.map((interest, i) => <li key={i}>{interest}</li>)}</ul>}
          {profile.prompts.map(({ question, answer }, i) => <div className="profile-prompt" key={i}><h3>{question}</h3><p>{answer}</p></div>)}
          {flags.music_chemistry && <div className="profile-prompt"><h3>Music</h3><ProfileMusic taste={profile.music_taste} />
            <Link className="interaction-button" to="/music">Music preferences</Link></div>}
        </Section>
        <Section title="Profile poll">
          <PollEditor key={profile.poll?.id ?? "new-poll"} poll={profile.poll} busy={busy}
            onSave={draft => run(async () => { await update("/poll", "PUT", draft); }, "Poll saved.")}
            onDelete={() => void run(async () => { await update("/poll", "DELETE"); }, "Poll removed.")} />
        </Section>
        <Section title="Voice prompt">
          <VoiceEditor voice={profile.voice} busy={busy}
            onSave={audio => run(async () => { await update("/voice", "PUT", audio); }, "Voice prompt published.")}
            onDelete={() => void run(async () => { await update("/voice", "DELETE"); }, "Voice prompt removed.")} />
        </Section>
        <Section title="Profile suggestions"><ProfileSuggestions profile={profile} /></Section>
        <VerificationPanel busy={busy} upload={(e) => upload(e, "verify")} />
      </div>
    </> : <div className="profile-grid privacy-grid">
      {privacyGroups.map(({ title, controls }) => <Section key={title} title={title}>
        {controls.filter(([key]) => key !== "blind_match_opt_in" || flags.blind_match).map(([key, label, description]) => <label key={key} className="profile-toggle">
          <span><strong>{label}</strong><small>{key === "is_incognito" && !flags.blind_match
            ? "Your profile is visible to eligible students you like." : description}</small></span>
          <input type="checkbox" checked={profile[key]} disabled={busy} onChange={(event) => {
            const value = event.currentTarget.checked;
            void run(async () => { await update("/me", "PUT", { [key]: value }); }, "Privacy preference saved.");
          }} />
        </label>)}
      </Section>)}
      <Section title="Discovery preferences">
        <form key={JSON.stringify([profile.interested_in, profile.min_age, profile.max_age, profile.exclude_same_department, profile.exclude_same_year])}
          className="profile-form" onSubmit={(event) => {
            event.preventDefault();
            const fields = new FormData(event.currentTarget);
            void run(async () => { await update("/me", "PUT", {
              interested_in: fields.getAll("interested_in"), min_age: Number(fields.get("min_age")), max_age: Number(fields.get("max_age")),
              exclude_same_department: fields.has("department"), exclude_same_year: fields.has("year"),
            }); }, "Discovery preferences saved.");
          }}>
          <fieldset><legend>Who you want to meet</legend><div className="profile-checks">
            {genders.map(([key, label]) => <label key={key}><input type="checkbox" name="interested_in" value={key} defaultChecked={profile.interested_in.includes(key)} />{label}</label>)}
          </div></fieldset>
          <div className="profile-fields">
            <label>Minimum age<input type="number" name="min_age" min={18} max={99} required defaultValue={profile.min_age} /></label>
            <label>Maximum age<input type="number" name="max_age" min={18} max={99} required defaultValue={profile.max_age} /></label>
          </div>
          <div className="profile-checks">
            <label><input type="checkbox" name="department" defaultChecked={profile.exclude_same_department} />Exclude my department</label>
            <label><input type="checkbox" name="year" defaultChecked={profile.exclude_same_year} />Exclude my graduation year</label>
          </div>
          <button className="interaction-button primary" disabled={busy}>Save Discovery preferences</button>
        </form>
      </Section>
      <Section title="Matching preferences">
        <DiscoveryPreferenceEditor key={JSON.stringify(profile.discovery_preferences)} initial={profile.discovery_preferences} busy={busy}
          onSave={settings => void run(async () => { await update("/discovery-preferences", "PUT", settings); },
            "Matching preferences saved.")} />
      </Section>
      <Section title="Notifications">
        <p>Choose which updates appear in your in-app inbox.</p>
        <Link className="interaction-button" to="/notifications">Notification preferences</Link>
      </Section>
      <Section title="Blocked accounts">
        <p>Blocking hides profiles and photos in both directions and closes chat access. You can report concerns from a conversation or a hangout.</p>
        {blocks.isPending && <p role="status">Loading blocked accounts…</p>}
        {blocks.isError && <button className="interaction-button" onClick={() => void blocks.refetch()}>Retry blocked accounts</button>}
        {blocks.data?.length === 0 && <p>No blocked accounts.</p>}
        {blocks.data?.map((user) => <div key={user.user_id} className="profile-toggle">
          <span>{user.display_name}</span><button className="interaction-button" disabled={busy} onClick={() => void run(async () => {
            await apiFetch("/api/v1/safety/block/" + user.user_id, { method: "DELETE" });
            await Promise.all(["blocked-users", "matches", "discovery", "likes", "activities"].map((key) => client.invalidateQueries({ queryKey: [key] })));
          }, "Account unblocked.")}>Unblock</button>
        </div>)}
        <Link className="interaction-button" to="/chat">Go to Chats</Link>
      </Section>
      <Section title="Your account data">
        <p>Your institutional email and date of birth stay private. The export contains your account and profile details.</p>
        <div className="profile-actions">
          <button className="interaction-button" disabled={busy} onClick={() => void run(exportData, "Profile export downloaded.")}>Download profile data</button>
          {profile.voice && <a href={profile.voice.url} download="afterclass-voice.wav" className="interaction-button">Download voice recording</a>}
          <button className="interaction-button profile-danger" disabled={busy} onClick={() => show("delete")}>Delete account</button>
        </div>
      </Section>
    </div>}

    {panel && <InteractionDialog title={{ edit: "Edit profile", preview: "Public profile preview", remove: "Remove photo?", delete: "Delete your account?", signout: "Sign out?" }[panel]}
      onClose={() => show(undefined)} closeable={!busy}>
      {error && <p className="profile-error" role="alert">{error}</p>}
      {panel === "edit" && <EditForm profile={profile} busy={busy} onSave={(fields) => void run(
        async () => { await update("/me", "PUT", fields); }, "Profile saved.", true,
      )} />}
      {panel === "preview" && <div className="like-profile-body profile-stack">
        {profile.is_paused && <p>Discovery is paused. Other students cannot see your profile or photos.</p>}
        {!profile.is_paused && profile.is_incognito && <p>Only eligible students you like can see this profile.</p>}
        {preview.isPending && <p role="status">Loading preview…</p>}
        {preview.isError && <button className="interaction-button" onClick={() => void preview.refetch()}>Retry preview</button>}
        {preview.data && <><h3>{preview.data.display_name}, {preview.data.age}</h3><ProfileDetails card={preview.data} showCompatibility={false} /></>}
      </div>}
      {panel === "remove" && <div className="profile-stack">
        <p>This photo will be removed from your profile.</p>
        <button className="interaction-button profile-danger" disabled={busy} onClick={() => void run(
          async () => { await update("/photos/" + photo.id, "DELETE"); }, "Photo removed.", true,
        )}>Confirm photo removal</button>
      </div>}
      {panel === "delete" && <div className="profile-stack">
        <p>This permanently closes your account and removes your active profile, photos, and conversations. It cannot be undone.</p>
        <button className="interaction-button profile-danger" disabled={busy} onClick={() => void run(async () => {
          await apiFetch(root + "/me", { method: "DELETE" });
          await useAuthStore.getState().logout();
        }, "", true)}>Permanently delete account</button>
      </div>}
      {panel === "signout" && <div className="profile-stack">
        <p>You will need to sign in again to use AfterClass.</p>
        <div className="profile-actions">
          <button className="interaction-button" onClick={() => show(undefined)}>Stay signed in</button>
          <button className="interaction-button profile-danger" onClick={() => void useAuthStore.getState().logout()}>Sign out</button>
        </div>
      </div>}
    </InteractionDialog>}
  </div>;
}
