import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import type { GameCard } from "@/components/games/gameTypes";

export const experiences = "/api/v1/experiences";
export const scopePath = (match: number) => experiences + "/" + match;

export type Recording = { title: string; artist: string };
export type MusicTaste = {
  artists: string[]; genres: string[]; anthem: string;
  songs?: Recording[]; albums?: Recording[]; current?: Recording | null;
  concerts?: string[]; prompts?: { key: string; answer: string; question?: string }[]; visible?: boolean;
};
export type Track = { track: string; artist: string; album: string; link: string; edition: string; note: string };
export const blankTrack = (): Track => ({ track: "", artist: "", album: "", link: "", edition: "", note: "" });
export type Reaction = "heart" | "repeat" | "surprise";
export const musicReactions: Record<Reaction, string> = { heart: "Heart", repeat: "On repeat", surprise: "Surprised" };
export type MusicAttachment = ({ kind: "unavailable" } | { kind: "track"; track: Track }
  | { kind: "playlist"; id: string; title: string } | { kind: "aux"; id: string }) & { expires_at?: string };
export type PlaylistCard = {
  id: string; title: string; description: string; status: "active" | "archived"; version: number; mine: boolean; expires_at: string;
};
export type Playlist = PlaylistCard & { can_delete: boolean; tracks: (Track & {
  id: string; author: string; mine: boolean; my_reaction: Reaction | null; partner_reaction: Reaction | null;
})[] };
export type MusicScope = { playlists: PlaylistCard[]; shared: { kind: string; label: string }[];
  starter: string; playlist_limit: number; track_limit: number };
export type Idea = { id?: string; title: string; description: string; category?: string; activity?: string; budget?: string;
  minutes?: number; setting?: string; consideration?: string; interests?: string[]; saved?: boolean };
export type Library = { version: number; ideas: Idea[]; music_prompts: Record<string, string> };
export type DateState = "suggested" | "proposed" | "awaiting confirmation" | "agreed" | "completed" | "cancelled" | "finished";
export type PlanCard = GameCard & { state: DateState; title: string; revision: number; saved: boolean };
export type Bucket = { id: string; idea: Idea; mine: boolean; interested: boolean; saved: boolean; both_interested: boolean;
  plan: GameCard | null; state: DateState | null };
export type Dates = { bucket: Bucket[]; next_after: number | null; plans: PlanCard[]; next_plan: number | null };
export type TrackSource = { aux: { game_id: string; round: number; side: "you" | "partner" } } | { message_id: number };

export function useMusicScope(match?: number) {
  return useQuery({ queryKey: ["experiences", match, "music"], enabled: !!match, retry: false, gcTime: 0,
    queryFn: ({ signal }) => apiFetch<MusicScope>(scopePath(match!) + "/music", { signal }) });
}

export function useExperienceAction<T = unknown>() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ path, method, body }: { path: string; method: string; body?: object }) =>
      apiFetch<T>(path, { method, body: body ? JSON.stringify(body) : undefined }),
    onSuccess: (_, { path }) => {
      for (const key of ["experiences", "games", "messages", "notifications", "campus-hub"]) {
        void client.invalidateQueries({ queryKey: [key] });
      }
      if (path.startsWith("/api/v1/discovery/")) void client.invalidateQueries({ queryKey: ["date-ideas"] });
    },
  });
}
