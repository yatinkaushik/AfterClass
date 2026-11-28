import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { EyeOff, Plus, Trash2, Upload } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { MatchUserPreview, Profile } from "@/types/api";

export function ProfilePage() {
  const queryClient = useQueryClient();
  const pushToast = useAuthStore((s) => s.pushToast);

  const { data: profile, isLoading } = useQuery({
    queryKey: ["me"],
    queryFn: () => apiFetch<Profile>("/api/v1/profile/me"),
  });

  const { data: blockedUsers = [] } = useQuery({
    queryKey: ["blocked-users"],
    queryFn: () => apiFetch<MatchUserPreview[]>("/api/v1/safety/blocks"),
  });

  const [bio, setBio] = useState("");
  const [intent, setIntent] = useState<Profile["intent"]>("open_to_anything");
  const [isIncognito, setIsIncognito] = useState(false);
  const [visibility, setVisibility] = useState({
    is_paused: false, show_department: true, hide_graduation_year: false, secret_crush_opt_in: true, show_read_receipts: true,
  });
  const [interestsText, setInterestsText] = useState("");
  const [personality, setPersonality] = useState({
    social_energy: 3,
    spontaneity: 3,
    night_owl: 3,
    deep_talk: 3,
    adventure: 3,
  });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (profile) {
      setBio(profile.bio);
      setIntent(profile.intent);
      setIsIncognito(profile.is_incognito);
      setVisibility({
        is_paused: profile.is_paused,
        show_department: profile.show_department,
        hide_graduation_year: profile.hide_graduation_year,
        secret_crush_opt_in: profile.secret_crush_opt_in,
        show_read_receipts: profile.show_read_receipts,
      });
      setInterestsText(profile.interests.join(", "));
      setPersonality(profile.personality);
    }
  }, [profile]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await apiFetch("/api/v1/profile/me", {
        method: "PUT",
        body: JSON.stringify({
          bio,
          intent,
          is_incognito: isIncognito,
          ...visibility,
          interests: interestsText
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          personality,
        }),
      });
      queryClient.invalidateQueries({ queryKey: ["me"] });
      queryClient.invalidateQueries({ queryKey: ["discovery"] });
      pushToast({ title: "Profile updated!", tone: "success" });
    } catch (err: any) {
      pushToast({ title: "Update failed", body: err.message, tone: "error" });
    } finally {
      setSaving(false);
    }
  };

  const handlePhotoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      await apiFetch("/api/v1/profile/photos", { method: "POST", body: form });
      queryClient.invalidateQueries({ queryKey: ["me"] });
      pushToast({ title: "Photo uploaded (EXIF stripped)", tone: "success" });
    } catch (err: any) {
      pushToast({ title: "Upload failed", body: err.message, tone: "error" });
    }
  };

  const handleDeletePhoto = async (photoId: string) => {
    await apiFetch(`/api/v1/profile/photos/${photoId}`, { method: "DELETE" });
    queryClient.invalidateQueries({ queryKey: ["me"] });
  };

  const handleUnblock = async (userId: number) => {
    await apiFetch(`/api/v1/safety/block/${userId}`, { method: "DELETE" });
    queryClient.invalidateQueries({ queryKey: ["blocked-users"] });
    pushToast({ title: "User unblocked" });
  };

  if (isLoading || !profile) {
    return <p className="text-sm text-[var(--ac-muted)]">Loading profile...</p>;
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[var(--ac-text)]">Your Campus Profile</h1>
        <p className="text-xs text-[var(--ac-muted)]">
          @{profile.handle} · {profile.campus.name}
        </p>
      </div>

      {/* Photos */}
      <div className="rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] p-6">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[var(--ac-text)]">Profile Photos (EXIF Stripped)</h2>
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-white/10 px-3 py-1.5 text-xs font-semibold text-[var(--ac-text)] hover:bg-white/15">
            <Upload className="h-3.5 w-3.5" /> Add Photo
            <input type="file" accept="image/*" className="hidden" onChange={handlePhotoUpload} />
          </label>
        </div>
        <div className="mt-4 grid grid-cols-3 gap-3 sm:grid-cols-6">
          {profile.photos.map((ph) => (
            <div key={ph.id} className="group relative aspect-[3/4] overflow-hidden rounded-2xl bg-[var(--ac-surface-2)]">
              <img src={ph.thumb_url} alt="Profile" className="h-full w-full object-cover" />
              <button
                type="button"
                onClick={() => handleDeletePhoto(ph.id)}
                className="absolute right-1.5 top-1.5 rounded-lg bg-black/70 p-1 text-red-300 opacity-0 transition group-hover:opacity-100"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
          {profile.photos.length === 0 && (
            <div className="col-span-3 flex aspect-[3/2] items-center justify-center rounded-2xl border border-dashed border-[var(--ac-border)] text-xs text-[var(--ac-muted)]">
              <Plus className="mr-1 h-4 w-4" /> Upload a photo
            </div>
          )}
        </div>
      </div>

      {/* Profile Form */}
      <form onSubmit={handleSave} className="space-y-5 rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] p-6">
        <div className="flex items-center justify-between rounded-2xl border border-violet-500/25 bg-violet-500/10 p-4">
          <div className="flex items-center gap-3">
            <EyeOff className="h-5 w-5 text-violet-300" />
            <div>
              <p className="text-sm font-semibold text-[var(--ac-text)]">Incognito Discovery</p>
              <p className="text-xs text-[var(--ac-muted)]">
                Hide from general discovery. Only people you like can see your profile.
              </p>
            </div>
          </div>
          <input
            type="checkbox"
            aria-label="Incognito Discovery"
            checked={isIncognito}
            onChange={(e) => setIsIncognito(e.target.checked)}
            className="h-5 w-5 accent-violet-500"
          />
        </div>

        <fieldset className="space-y-1">
          <legend className="text-sm font-semibold">Profile visibility</legend>
          {([
            ["is_paused", "Pause Discovery"],
            ["show_department", "Show my department"],
            ["hide_graduation_year", "Hide my graduation year"],
            ["secret_crush_opt_in", "Allow Secret Crush"],
            ["show_read_receipts", "Share chat read receipts"],
          ] as const).map(([key, label]) => (
            <label className="flex min-h-11 items-center justify-between gap-2 text-sm" key={key}>
              {label}
              <input className="size-5 accent-violet-500" type="checkbox" checked={visibility[key]} onChange={(event) =>
                setVisibility({ ...visibility, [key]: event.target.checked })
              } />
            </label>
          ))}
        </fieldset>

        <div>
          <label className="text-xs font-medium text-[var(--ac-text)]">Looking For</label>
          <select
            value={intent}
            onChange={(e) => setIntent(e.target.value as Profile["intent"])}
            className="mt-1 w-full rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3.5 py-2.5 text-sm text-[var(--ac-text)]"
          >
            <option value="dating">Dating</option>
            <option value="friends">Campus Friends</option>
            <option value="activity_partner">Activity Partner</option>
            <option value="open_to_anything">Open to Anything</option>
          </select>
        </div>

        <div>
          <label className="text-xs font-medium text-[var(--ac-text)]">Bio</label>
          <textarea
            rows={3}
            value={bio}
            onChange={(e) => setBio(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] p-3 text-sm text-[var(--ac-text)]"
          />
        </div>

        <div>
          <label className="text-xs font-medium text-[var(--ac-text)]">Interests (comma separated)</label>
          <input
            value={interestsText}
            onChange={(e) => setInterestsText(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3.5 py-2.5 text-sm text-[var(--ac-text)]"
          />
        </div>

        <div className="space-y-3 border-t border-[var(--ac-border)] pt-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--ac-muted)]">
            Personality Compatibility Sliders (1–5)
          </h3>
          {(
            [
              ["social_energy", "Social Energy"],
              ["spontaneity", "Spontaneity"],
              ["night_owl", "Night Owl"],
              ["deep_talk", "Deep Conversations"],
              ["adventure", "Campus & Weekend Adventure"],
            ] as const
          ).map(([key, label]) => (
            <div key={key} className="flex items-center justify-between gap-4">
              <span className="w-48 text-xs text-[var(--ac-text)]">{label}</span>
              <input
                type="range"
                min={1}
                max={5}
                value={personality[key]}
                onChange={(e) =>
                  setPersonality((p) => ({ ...p, [key]: Number(e.target.value) }))
                }
                className="flex-1 accent-rose-500"
              />
              <span className="w-6 text-right text-xs font-bold text-[var(--ac-rose-ink)]">
                {personality[key]}
              </span>
            </div>
          ))}
        </div>

        <button
          type="submit"
          disabled={saving}
          className="w-full rounded-xl bg-gradient-to-r from-rose-600 to-purple-600 py-2.5 text-sm font-semibold text-white"
        >
          {saving ? "Saving..." : "Save Profile"}
        </button>
      </form>

      {/* Blocked Users */}
      {blockedUsers.length > 0 && (
        <div className="rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] p-6">
          <h2 className="text-sm font-semibold text-[var(--ac-text)]">Blocked Users</h2>
          <div className="mt-3 space-y-2">
            {blockedUsers.map((u) => (
              <div
                key={u.user_id}
                className="flex items-center justify-between rounded-xl bg-[var(--ac-surface-2)] px-3.5 py-2.5 text-xs"
              >
                <span>
                  {u.display_name} (@{u.handle})
                </span>
                <button
                  onClick={() => handleUnblock(u.user_id)}
                  className="text-[var(--ac-rose-ink)] hover:underline"
                >
                  Unblock
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Danger Zone: Account Deletion */}
      <div className="rounded-3xl border border-red-500/20 bg-red-500/5 p-6">
        <h2 className="text-sm font-semibold text-[var(--ac-danger)]">Delete Account</h2>
        <p className="mt-1 text-xs text-[var(--ac-muted)]">
          Permanently remove your profile, photos, matches, and messages from AfterClass.
        </p>
        <button
          type="button"
          onClick={async () => {
            if (!window.confirm("Permanently delete your AfterClass account? This cannot be undone.")) return;
            await apiFetch("/api/v1/profile/me", { method: "DELETE" });
            useAuthStore.getState().logout();
          }}
          className="mt-3 rounded-xl border border-red-500/40 bg-red-500/15 px-4 py-2 text-xs font-semibold text-[var(--ac-danger)] hover:bg-red-500/25"
        >
          Delete My Account
        </button>
      </div>
    </div>
  );
}
