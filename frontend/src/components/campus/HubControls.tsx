import { useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { InteractionDialog } from "@/components/InteractionDialog";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";

export const hub = "/api/v1/campus-hub";
export const activityLabels = {
  coffee: "Coffee", lunch: "Lunch", walk: "Campus walk", music: "Music", gym: "Gym", sports: "Sports",
  movie: "Movie", exploring: "Explore nearby", conversation: "Casual conversation", study: "Study together",
  placement: "Placement preparation",
};
export const windowLabels = {
  now: "Free now", lunch: "Lunch break", after_class: "After classes", evening: "This evening",
  tomorrow: "Tomorrow", weekend: "This weekend", custom: "Custom window",
};
export const studyLabels = {
  dsa: "DSA preparation", placement: "Placement preparation", exams: "Exam revision", programming: "Programming",
  projects: "Project collaboration", hackathons: "Hackathon preparation", languages: "Language learning", general: "General study",
};
export const intentionLabels = { friendship: "Friendship", dating: "Dating", either: "Either" };
export type Intention = keyof typeof intentionLabels;
export type Kind = "availability" | "study";
export type Details = {
  activities?: (keyof typeof activityLabels)[]; window?: keyof typeof windowLabels; intention?: Intention;
  description?: string; topic?: keyof typeof studyLabels; subjects?: string; skills?: string; goals?: string;
  cadence?: "once" | "recurring";
};
export interface Listing {
  kind: Kind; details: Details; starts_at?: string; expires_at: string; status: "active" | "paused" | "expired";
}
export interface Peer {
  user_id: number; display_name: string; intentions: Exclude<Intention, "either">[]; shared_interests: string[];
}
export type ListedPeer = Listing & Peer & { overlap?: boolean };
export interface PeoplePage<T extends Peer> { items: T[]; next_after: number | null }

export function useHub<T>(path: string, enabled = true) {
  return useQuery({ queryKey: ["campus-hub", path], queryFn: () => apiFetch<T>(hub + path), enabled,
    staleTime: 0, refetchInterval: path.startsWith("/conversations/") ? 5000 : 30_000 });
}

export function useHubAction<T = unknown>() {
  const client = useQueryClient();
  const toast = useAuthStore(state => state.pushToast);
  return useMutation({
    mutationFn: ({ path, method, body }: { path: string; method: string; body?: object }) =>
      apiFetch<T>(hub + path, { method, body: body ? JSON.stringify(body) : undefined }),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["campus-hub"] }),
    onError: (error: Error) => toast({ title: "Campus Hub update failed", body: error.message, tone: "error" }),
  });
}

export function QueryState({ query, label }: {
  query: { isPending: boolean; isError: boolean; refetch: () => unknown }; label: string;
}) {
  if (query.isPending) return <p role="status">Loading {label}…</p>;
  if (query.isError) return <div className="campus-hub-card">
    <p role="alert">Couldn’t load {label}.</p>
    <button className="interaction-button" onClick={() => void query.refetch()}>Try again</button>
  </div>;
  return null;
}

export function Options({ labels }: { labels: Record<string, string> }) {
  return <>{Object.entries(labels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</>;
}

export function timeLabel(value: string, zone?: string) {
  return new Intl.DateTimeFormat(undefined, {
    timeZone: zone, weekday: "short", month: "short", day: "numeric",
    hour: "numeric", minute: "2-digit", timeZoneName: "short",
  }).format(new Date(value));
}

export function dateInput(value?: string) {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.valueOf() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

export function InviteButton({ person, kind, activities, eventId }: {
  person: Peer; kind: Kind | "event"; activities?: (keyof typeof activityLabels)[]; eventId?: string;
}) {
  const [open, setOpen] = useState(false);
  const action = useHubAction();
  const toast = useAuthStore(state => state.pushToast);
  return <>
    <button className="interaction-button primary" onClick={() => { action.reset(); setOpen(true); }}>Invite {person.display_name}</button>
    {open && <InteractionDialog title={`Invite ${person.display_name}`} onClose={() => setOpen(false)} closeable={!action.isPending}>
      <p>They can accept or decline. An accepted invitation opens a conversation in Campus Hub.</p>
      <form className="campus-hub-form" onSubmit={event => {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        action.mutate({ path: "/requests", method: "POST", body: {
          target_user_id: person.user_id, kind, event_id: eventId,
          activity: fields.get("activity") || undefined,
          intention: fields.get("intention"), intro: fields.get("intro"),
        } }, { onSuccess: () => {
          setOpen(false);
          toast({ title: "Campus invitation sent", tone: "success" });
        } });
      }}>
        {activities && <label>Activity<select name="activity">
          {activities.map(key => <option key={key} value={key}>{activityLabels[key]}</option>)}
        </select></label>}
        <label>Invitation intention<select name="intention">
          {person.intentions.map(key => <option key={key} value={key}>{kind === "study" ? "Academic study" : intentionLabels[key]}</option>)}
        </select></label>
        <label>Introduction (optional)<textarea name="intro" rows={3} maxLength={240} /></label>
        {action.error && <p role="alert">{action.error.message}</p>}
        <button className="interaction-button primary" disabled={action.isPending}>Send invitation</button>
      </form>
    </InteractionDialog>}
  </>;
}

export function PeerCard({ person, children, actions }: { person: Peer; children?: ReactNode; actions: ReactNode }) {
  return <article className="campus-hub-card">
    <h3>{person.display_name}</h3>
    {children}
    {!!person.shared_interests.length && <p className="campus-hub-common">Shared interests · {person.shared_interests.join(", ")}</p>}
    <div className="campus-hub-actions">{actions}</div>
  </article>;
}
