import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import type { Reaction } from "@/types/api";

export const path = "/api/v1/double-dates";
export const keys = ["double-dates"] as const;
export const media = (pair: string, kind: "avatar" | "photo", id: string | number, group?: string) =>
  `/uploads/double-dates/pairs/${pair}/${kind}/${id}${group ? `?group=${group}` : ""}`;

export type Person = { id: number; name: string; avatar?: boolean; pair_id?: string; interests?: string[] };
export type Revision = {
  version: number; name: string; intro: string; interests: string[]; activities: string[];
  budget: string; availability: string[]; date_preference: string; prompts: Record<string, string>; photo_id: string | null;
};
export type PairCard = Revision & { id: string; members: Person[]; shared?: string[]; saved?: boolean };
export type MyPair = {
  id: string; members: Person[]; paused: boolean; published: Revision | null; draft: Revision | null; approved_by_you: boolean;
};
export type Group = {
  id: string; status: "pending" | "active"; participants: Person[]; confirmed: boolean; muted: boolean;
  archived: boolean; read_through: number; unread?: boolean; revision?: string; expires_at?: string; pairs?: PairCard[];
};
export type Hub = {
  me: number; pair: MyPair | null;
  restricted: boolean; can_dissolve: boolean;
  invitations: { id: string; incoming: boolean; claimed: boolean; expires_at: string }[];
  interests: { pair: PairCard; outgoing: boolean; status: "proposed" | "complete"; approved_by_you: boolean }[];
  groups: (Group | { id: string; status: "closed" })[];
  options: { activities: string[]; budgets: string[]; windows: string[]; prompts: Record<string, string> };
};
export type Message = {
  id: number; sender: number; mine: boolean; kind: "text" | "voice"; content: string; deleted: boolean;
  created_at: string; edited: boolean; voice_url: string | null;
  reply: { id: number; available: boolean; name?: string; text?: string } | null;
  reactions: { emoji: Reaction; count: number; mine: boolean }[];
};
export type Vibe = {
  id: string; status: "open" | "revealed"; expires_at: string; answered: boolean;
  questions: { id: string; prompt: string; options: string[] }[];
  results?: { summary: { counts: number[]; skipped: number }[]; participants: { id: number; answers: Answer[] }[] };
};
export type Answer = number | null;
export type Preference = { option: string; strict: boolean };
export type Plan = {
  id: string; version: number; status: "collecting" | "proposed" | "agreed"; saved: boolean; shared_at: string | null;
  your_choices: Record<string, Preference> | null; approved_by_you: boolean;
  proposal: { venue: string; categories: Record<string, { suggestion: string | null; alternatives: string[]; firm_conflict: boolean }> } | null;
};
export type Activities = {
  starters: string[]; icebreakers: string[]; vibe: Vibe | null; plan: Plan | null; saved: Plan[]; menus: Record<string, string[]>;
};

type Operation = { at: string; method?: string; body?: unknown; options?: RequestInit };

export function useDoubleDateAction<T = unknown>() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ at, method = "POST", body, options }: Operation) =>
      apiFetch<T>(path + at, body === undefined ? { method, ...options } : { method, body: JSON.stringify(body) }),
    onSuccess: () => void client.invalidateQueries({ queryKey: keys }),
    onError: () => void client.invalidateQueries({ queryKey: keys }),
  });
}

export function groupName(group: Group, me: number) {
  return group.participants.filter(person => person.id !== me).map(person => person.name.split(" ")[0]).join(", ");
}
