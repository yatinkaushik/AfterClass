import { AudioLines, Coffee, Dices, Disc3, Gamepad2, Lightbulb, Sparkles, Split } from "lucide-react";
import type { DateState, Idea, Reaction, Track } from "@/components/experiences/data";

export const gameLabels = {
  vibe: { title: "Vibe Check", icon: Sparkles },
  truths: { title: "Two Truths and a Lie", icon: Dices },
  date: { title: "Build a Date", icon: Coffee },
  aux: { title: "Pass the Aux", icon: Disc3 },
  roulette: { title: "Date Roulette", icon: Dices },
  rapid: { title: "Rapid Fire", icon: AudioLines },
  rather: { title: "Would You Rather", icon: Split },
  favourite: { title: "Guess My Favourite", icon: Lightbulb },
};

export type GameKind = keyof typeof gameLabels;
export type GameStatus = "pending" | "accepted" | "active" | "ready" | "completed" | "declined" | "withdrawn" | "cancelled" | "expired";
export type GameCard = {
  id: string; kind: GameKind; status: GameStatus; invited_by_you: boolean;
  round: number; round_count: number; expires_at: string; shared_at: string | null; your_turn?: boolean;
};
export type GameCatalogueItem = {
  kind: GameKind; title: string; description: string; minutes: string; depth: string; rounds: number[];
};
export type GamePage = {
  live: GameCard[]; history: GameCard[]; next_before: number | null;
  catalogue: GameCatalogueItem[]; muted: boolean; archived: boolean;
};
export type GameAnswer = string | number | null;
export type Question = { id: string; category: string; prompt: string; options: string[] };
export type SurveyResult = {
  questions: { question: Question; mine: GameAnswer; other: GameAnswer; skipped: boolean; shared: boolean }[];
  compared: number; shared: number; starter: string | null;
};
type TurnAnswer = { category?: string; label?: string; custom?: boolean; statements?: string[]; lie?: number; explanation?: string };
export type TurnResult = {
  round: number; you_authored: boolean; answer: TurnAnswer; guess: number | string;
  judgement?: "correct" | "close" | "different";
};
export type GameMenu = { id: string; label: string; options: string[]; multiple?: boolean };
export type DateChoices = Record<string, { option: string; strict: boolean }>;
export type RouletteChoices = Record<string, { options: string[]; strict: boolean }>;
export type DatePlan = {
  categories: { id: string; label: string; suggested: string | null; alternatives: string[] }[];
  revision: number; confirmations: { you: boolean; partner: boolean }; saved: boolean;
  state: DateState; confirmed_occurrence: boolean;
  idea?: Idea | null; window?: string | null; setting?: string | null; food?: string | null;
  bucket_id?: string; empty_reason?: string | null;
};
export type GameDetail = GameCard & {
  phase?: "answer" | "guess" | "judge" | "plan";
  questions?: Question[]; your_answers?: Record<string, GameAnswer>; result?: SurveyResult;
  you_author?: boolean; rounds?: TurnResult[]; visible_prompt?: TurnAnswer; guess_for_review?: string;
  menus?: GameMenu[]; your_choices?: DateChoices | null; partner_choices?: DateChoices; plan?: DatePlan;
  roulette_choices?: RouletteChoices;
  theme?: { id: string; prompt: string }; available_themes?: { id: string; prompt: string }[];
  aux_rounds?: { number: number; theme: string; yours: Track | null; partner: Track | null;
    your_reaction: Reaction | null; partner_reaction: Reaction | null }[];
};

export type GameAction = (action: string, data?: Record<string, unknown>) => void;

export function gameState(game: GameCard) {
  switch (game.status) {
    case "pending": return game.invited_by_you ? "Invitation sent" : "Waiting for your acceptance";
    case "accepted": return "Ready to start";
    case "active": return game.your_turn ? "Your turn" : game.kind === "date" || game.kind === "roulette" ? "Plan in progress" : "Waiting for the other player";
    case "ready": return "Ready to reveal";
    case "completed": return "Completed";
    case "declined": return "Declined";
    case "withdrawn": return "Invitation withdrawn";
    case "cancelled": return "Cancelled";
    case "expired": return "Expired";
  }
}

export { Gamepad2 };
