export type Kind = "text" | "photo" | "poll" | "music" | "activity";
export type Audience = "matches" | "campus" | "selected";
export type MomentReaction = "heart" | "laugh" | "fire" | "surprise" | "thumbs_up" | "relatable";
export const momentsPath = "/api/v1/moments";

export const audiences: Record<Audience, { label: string; detail: string }> = {
  matches: { label: "Romantic matches", detail: "Only your current romantic matches can see it." },
  selected: { label: "Selected connections", detail: "Share with specific matches or accepted Campus Hub connections." },
  campus: { label: "Eligible campus students", detail: "Visible in Campus Moments to students who meet both profiles' Discovery rules." },
};

export const momentReactions: Record<MomentReaction, { label: string; emoji: string }> = {
  heart: { label: "Heart", emoji: "♥" }, laugh: { label: "Laugh", emoji: "😂" }, fire: { label: "Fire", emoji: "🔥" },
  surprise: { label: "Surprise", emoji: "😮" }, thumbs_up: { label: "Thumbs up", emoji: "👍" },
  relatable: { label: "Relatable", emoji: "🤝" },
};

export type MomentItem = {
  id: string; kind: Kind; category: string; audience: Audience; text: string; created_at: string; expires_at: string;
  content: { track?: string; artist?: string; album?: string; link?: string; activity?: string };
  author: { id: number; name: string; avatar: string | null }; photo: string | null;
  options: { position: number; label: string }[];
  my_vote: number | null; my_reaction: MomentReaction | null; saved: boolean; seen: boolean; mine: boolean;
  reply: { kind: "match"; id: number } | { kind: "campus"; id: string } | null;
  can_like: boolean; shared: string[];
  results?: { total: number; counts: Record<number, number> } | null; minimum_votes?: number;
  recipient_ids?: number[]; private_reactions?: { name: string; value: MomentReaction }[];
};

export type Settings = { enabled: boolean; eligible: boolean; available: boolean; archive: boolean; poll_updates: boolean;
  categories: string[]; activities: string[]; text_limit: number; active_limit: number; hours: number; archive_days: number };
export type Connection = { id: number; name: string; kind: "match" | "campus" };
export type Page = { items: MomentItem[]; next: number | null };
export type Own = {
  active: (MomentItem | Pick<MomentItem, "id" | "kind" | "category" | "text" | "audience" | "expires_at">)[];
  archive: { id: string; kind: Kind; category: string; text: string; expired_at: string }[]; next: number | null;
};

export type Draft = { kind: Kind; text: string; category: string; audience: Audience; recipient_ids: number[];
  options: string[]; track: string; artist: string; album: string; link: string; activity: string };

export function freshDraft(): Draft {
  return { kind: "text", text: "", category: "Campus life", audience: "matches", recipient_ids: [],
    options: ["", ""], track: "", artist: "", album: "", link: "", activity: "Badminton" };
}
