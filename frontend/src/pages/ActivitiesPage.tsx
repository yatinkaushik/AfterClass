import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar, MapPin, Plus, Users, X } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { ActivityItem, Profile } from "@/types/api";

const CATEGORIES = [
  { id: "", label: "All Vibes" },
  { id: "coffee", label: "Coffee" },
  { id: "sports", label: "Sports" },
  { id: "study", label: "Study / Build" },
  { id: "music", label: "Music" },
  { id: "food", label: "Food" },
  { id: "gaming", label: "Gaming" },
  { id: "explore", label: "Explore" },
];

export function ActivitiesPage() {
  const queryClient = useQueryClient();
  const pushToast = useAuthStore((s) => s.pushToast);
  const [category, setCategory] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [newCat, setNewCat] = useState("coffee");
  const [spot, setSpot] = useState("Java Green");
  const [maxPeople, setMaxPeople] = useState(4);
  const [when, setWhen] = useState(() => {
    const d = new Date(Date.now() + 3 * 3600 * 1000);
    return d.toISOString().slice(0, 16);
  });

  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: () => apiFetch<Profile>("/api/v1/profile/me"),
  });

  const { data: activities = [], isLoading } = useQuery({
    queryKey: ["activities", category],
    queryFn: () =>
      apiFetch<ActivityItem[]>(
        `/api/v1/activities${category ? `?category=${category}` : ""}`
      ),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/v1/activities", {
        method: "POST",
        body: JSON.stringify({
          title,
          description,
          category: newCat,
          spot,
          scheduled_for: new Date(when).toISOString(),
          max_participants: maxPeople,
        }),
      });
      setShowCreate(false);
      setTitle("");
      setDescription("");
      queryClient.invalidateQueries({ queryKey: ["activities"] });
      pushToast({ title: "Campus hangout posted!", tone: "success" });
    } catch (err: any) {
      pushToast({ title: "Could not create hangout", body: err.message, tone: "error" });
    }
  };

  const toggleJoin = async (a: ActivityItem) => {
    try {
      if (a.is_joined) {
        await apiFetch(`/api/v1/activities/${a.id}/leave`, { method: "POST" });
      } else {
        await apiFetch(`/api/v1/activities/${a.id}/join`, {
          method: "POST",
          body: JSON.stringify({ note: "Count me in!" }),
        });
      }
      queryClient.invalidateQueries({ queryKey: ["activities"] });
    } catch (err: any) {
      pushToast({ title: "Action failed", body: err.message, tone: "error" });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[var(--ac-text)]">Campus Hangouts</h1>
          <p className="text-xs text-[var(--ac-muted)]">
            Meet friends, find activity partners, or grab filter coffee between lectures.
          </p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-rose-600 to-purple-600 px-4 py-2.5 text-xs font-semibold text-white"
        >
          <Plus className="h-4 w-4" /> Host a Hangout
        </button>
      </div>

      <div className="flex flex-wrap gap-2">
        {CATEGORIES.map((c) => (
          <button
            key={c.id}
            onClick={() => setCategory(c.id)}
            className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
              category === c.id
                ? "bg-rose-600 text-white"
                : "border border-[var(--ac-border)] bg-[var(--ac-surface)] text-[var(--ac-text)] hover:bg-[var(--ac-bg)]"
            }`}
          >
            {c.label}
          </button>
        ))}
      </div>

      {isLoading ? (
        <p className="text-sm text-[var(--ac-muted)]">Loading hangouts...</p>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {activities.map((a) => {
            const isCreator = me?.user_id === a.creator.user_id;
            return (
              <div
                key={a.id}
                className="flex flex-col justify-between rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] p-5"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <span className="rounded-full bg-purple-500/15 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-[var(--ac-lavender)]">
                      {a.category}
                    </span>
                    <span className="flex items-center gap-1 text-xs text-[var(--ac-muted)]">
                      <Users className="h-3.5 w-3.5" />
                      {a.participants.length}/{a.max_participants}
                    </span>
                  </div>
                  <h3 className="mt-3 text-lg font-bold text-[var(--ac-text)]">{a.title}</h3>
                  <p className="mt-1 text-sm text-[var(--ac-muted)]">{a.description}</p>

                  <div className="mt-4 space-y-1.5 text-xs text-[var(--ac-text)]">
                    <p className="flex items-center gap-1.5">
                      <MapPin className="h-3.5 w-3.5 text-[var(--ac-rose-ink)]" /> {a.spot}
                    </p>
                    <p className="flex items-center gap-1.5">
                      <Calendar className="h-3.5 w-3.5 text-[var(--ac-rose-ink)]" />
                      {new Date(a.scheduled_for).toLocaleString()}
                    </p>
                  </div>
                </div>

                <div className="mt-5 flex items-center justify-between border-t border-[var(--ac-border)] pt-3">
                  <div className="flex items-center gap-2">
                    <div className="flex -space-x-2">
                      {a.participants.slice(0, 4).map((p) => (
                        <div
                          key={p.user_id}
                          title={p.display_name}
                          className="flex h-7 w-7 items-center justify-center rounded-full border border-zinc-900 bg-[var(--ac-surface-2)] text-[10px] font-bold text-[var(--ac-text)]"
                        >
                          {p.photos[0] ? (
                            <img
                              src={p.photos[0].thumb_url}
                              alt={p.display_name}
                              className="h-full w-full rounded-full object-cover"
                            />
                          ) : (
                            p.display_name.slice(0, 2)
                          )}
                        </div>
                      ))}
                    </div>
                    <span className="text-xs text-[var(--ac-muted)]">by @{a.creator.handle}</span>
                  </div>

                  {isCreator ? (
                    <span className="rounded-xl bg-white/5 px-3 py-1.5 text-xs font-medium text-[var(--ac-text)]">
                      Hosting
                    </span>
                  ) : (
                    <button
                      onClick={() => toggleJoin(a)}
                      disabled={!a.is_joined && a.status === "full"}
                      className={`rounded-xl px-4 py-1.5 text-xs font-semibold transition ${
                        a.is_joined
                          ? "border border-[var(--ac-border)] bg-[var(--ac-surface-2)] text-[var(--ac-text)] hover:bg-[var(--ac-bg)]"
                          : "bg-rose-600 text-white hover:bg-rose-500 disabled:opacity-50"
                      }`}
                    >
                      {a.is_joined ? "Leave" : a.status === "full" ? "Full" : "Join Hangout"}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] p-6">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-semibold text-[var(--ac-text)]">Host a Campus Hangout</h3>
              <button onClick={() => setShowCreate(false)} className="text-[var(--ac-muted)] hover:text-[var(--ac-text)]">
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="mt-4 space-y-3">
              <input
                required
                minLength={4}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Sunset Chai at Java Green"
                className="w-full rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3.5 py-2.5 text-sm text-[var(--ac-text)]"
              />
              <textarea
                required
                minLength={8}
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="What's the plan?"
                className="w-full rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] p-3 text-sm text-[var(--ac-text)]"
              />
              <div className="grid grid-cols-2 gap-3">
                <select
                  value={newCat}
                  onChange={(e) => setNewCat(e.target.value)}
                  className="rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3 py-2 text-sm text-[var(--ac-text)]"
                >
                  {CATEGORIES.filter((c) => c.id).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                    </option>
                  ))}
                </select>
                <select
                  value={spot}
                  onChange={(e) => setSpot(e.target.value)}
                  className="rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3 py-2 text-sm text-[var(--ac-text)]"
                >
                  {(me?.campus.spots_json || ["Java Green", "UB", "Tech Park"]).map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <input
                  type="datetime-local"
                  value={when}
                  onChange={(e) => setWhen(e.target.value)}
                  className="rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3 py-2 text-xs text-[var(--ac-text)]"
                />
                <input
                  type="number"
                  min={2}
                  max={20}
                  value={maxPeople}
                  onChange={(e) => setMaxPeople(Number(e.target.value))}
                  className="rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3 py-2 text-sm text-[var(--ac-text)]"
                />
              </div>
              <button
                type="submit"
                className="w-full rounded-xl bg-rose-600 py-2.5 text-sm font-semibold text-white hover:bg-rose-500"
              >
                Post Hangout
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
