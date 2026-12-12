import type { MusicAttachment, MusicTaste } from "@/components/experiences/data";

export interface Campus {
  id: number;
  slug: string;
  name: string;
  short_name: string;
  email_domain: string;
  city: string;
  country: string;
  spots_json: string[];
  timezone_name?: string;
  is_active: boolean;
}

export interface PromptItem {
  question: string;
  answer: string;
}

export interface PersonalityTraits {
  social_energy: number;
  spontaneity: number;
  night_owl: number;
  deep_talk: number;
  adventure: number;
}

export interface ProfilePoll {
  id: string;
  question: string;
  answers: string[];
}

export interface VoicePrompt {
  id: string;
  url: string;
  duration_ms: number;
}

export interface PhotoItem {
  caption?: string;
  prompt?: string | null;
  id: string;
  url: string;
  thumb_url: string;
}

export type DiscoveryAttribute = "intent" | "communication" | "languages" | "region" | "food" | "smoking"
  | "drinking" | "social_energy" | "hobbies" | "ambitions" | "first_date";

export interface DiscoverySettings {
  attributes: Partial<Record<DiscoveryAttribute, { values: string[]; visible: boolean }>>;
  matching: Partial<Record<DiscoveryAttribute, { values: string[]; mode: "preferred" | "dealbreaker" }>>;
}

export interface Profile {
  discovery_preferences?: DiscoverySettings;
  poll?: ProfilePoll | null;
  voice?: VoicePrompt | null;
  user_id: number;
  handle: string;
  display_name: string;
  gender: string;
  pronouns: string | null;
  interested_in: string[];
  department: string;
  degree_level: string;
  graduation_year: number;
  bio: string;
  intent: "dating" | "friends" | "activity_partner" | "open_to_anything";
  prompts: PromptItem[];
  interests: string[];
  personality: PersonalityTraits;
  music_taste: MusicTaste;
  photos: PhotoItem[];
  is_incognito: boolean;
  show_department: boolean;
  show_read_receipts: boolean;
  hide_graduation_year: boolean;
  is_paused: boolean;
  secret_crush_opt_in: boolean;
  blind_match_opt_in: boolean;
  exclude_same_department: boolean;
  exclude_same_year: boolean;
  photo_verified: boolean;
  min_age: number;
  max_age: number;
  onboarding_completed: boolean;
  campus: Campus;
  age: number;
  is_verified: boolean;
  is_admin: boolean;
}

export interface OnboardingProfile extends Profile {
  birth_date: string;
  step: number;
  min_age: number;
  max_age: number;
}

export interface PhotoVerification {
  status: "not_submitted" | "pending" | "approved" | "rejected";
  pose_prompt: string;
  reviewer_notes: string | null;
  image_url: string | null;
}

export interface DiscoveryCard {
  attributes?: Partial<Record<DiscoveryAttribute, string[]>>;
  poll?: ProfilePoll | null;
  voice?: VoicePrompt | null;
  poll_context?: { question: string; answer: string } | null;
  user_id: number;
  handle: string;
  display_name: string;
  age: number;
  gender: string;
  department: string | null;
  degree_level: string;
  graduation_year: number | null;
  bio: string;
  intent: string;
  prompts: PromptItem[];
  interests: string[];
  photos: PhotoItem[];
  campus_name: string;
  photo_verified?: boolean;
  music_taste?: Profile["music_taste"];
  compatibility_reasons: string[];
  shared_interests?: string[];
  shared_music?: string[];
  daily_answer?: { question: string; answer: string; date: string } | null;
  pronouns?: string | null;
  liked_you_note: string | null;
  liked_item_type?: "photo" | "prompt" | "profile" | "daily_answer" | "poll" | "moment" | null;
  liked_item_ref?: string | null;
}

export interface LikeCard extends DiscoveryCard {
  interaction_kind: "like" | "super_note" | null;
  activity_at: string;
  unread: boolean;
  match_id: number | null;
}

export interface MatchUserPreview {
  user_id: number;
  handle: string;
  display_name: string;
  department: string | null;
  graduation_year: number | null;
  intent: string;
  photos: PhotoItem[];
}

export interface MatchItem {
  id: number;
  origin: string;
  compatibility_score: number;
  created_at: string;
  other_user: MatchUserPreview;
  last_message: string | null;
  last_message_at: string | null;
  unread_count: number;
  shared_interests: string[];
  shared_music?: string[];
  muted: boolean;
  archived: boolean;
  marked_unread: boolean;
  reminder_hours: number | null;
}

export interface SecretCrushItem {
  id: number;
  target_handle: string;
  is_revealed: boolean;
  revealed_at: string | null;
  created_at: string;
  matched_user: { handle: string; display_name: string; photo_url: string | null } | null;
  match_id: number | null;
  new_reveal: boolean;
}

export interface ActivityParticipant {
  user_id: number;
  display_name: string;
  photos: PhotoItem[];
}

export interface ActivityItem {
  id: number;
  title: string;
  description: string;
  category: string;
  spot: string;
  scheduled_for: string;
  max_participants: number;
  status: string;
  created_at: string;
  creator: ActivityParticipant;
  participants: ActivityParticipant[];
  participant_count: number;
  is_host: boolean;
  is_joined: boolean;
}

export type MomentContext = { id: string | null; expires_at: string | null };
export type ProfileMessageContext = { kind: "photo" | "prompt"; label: string; image_url: string | null; unavailable: boolean };

export interface MessageItem {
  music?: MusicAttachment | null;
  moment_context?: MomentContext | null;
  profile_context?: ProfileMessageContext | null;
  client_id: string | null;
  id: number;
  match_id: number;
  sender_id: number;
  content: string;
  message_type: string;
  is_read: boolean;
  created_at: string;
  edited_at: string | null;
  withdrawn: boolean;
  voice_url: string | null;
  duration_ms: number | null;
  reply: { id: number; sender_id: number | null; content: string | null; message_type: string | null } | null;
  opening_question: string | null;
  reactions: Partial<Record<Reaction, number>>;
  my_reaction: Reaction | null;
  can_edit: boolean;
  can_withdraw: boolean;
}

export type Reaction = "heart" | "laugh" | "fire" | "surprise" | "sad" | "thumbs_up";
export type OpeningCategory = "funny" | "personality" | "music" | "college" | "dating"
  | "hypothetical" | "deep" | "food" | "travel";
export type OpeningMove = { id: string; question: string; category: OpeningCategory };
export type ChatPreferences = { opening_moves: OpeningMove[]; match_note: string | null };
export type ConversationContext = { mine: ChatPreferences; other: ChatPreferences; starters: string[] };

export interface NotificationItem {
  expires_at?: string | null;
  id: number;
  type: string;
  title: string;
  body: string;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

export interface AdminStats {
  total_users: number;
  verified_users: number;
  active_matches: number;
  secret_crushes: number;
  mutual_crushes: number;
  open_activities: number;
  pending_reports: number;
  campuses_count: number;
}

export interface ReportItem {
  voice_id?: string | null;
    chat_audio?: boolean;
    chat_excerpt?: string | null;
    pair_photo?: boolean;
    moment_evidence?: { kind: string; text: string; content: { track?: string; artist?: string; album?: string; link?: string; activity?: string }; options: string[] };
    moment_photo?: boolean;
    can_remove_moment?: boolean;
  id: number;
  reporter_id: number;
  reported_user_id: number;
  reported_handle: string;
  category: string;
  details: string;
  status: string;
  admin_notes: string | null;
  created_at: string;
  resolved_at: string | null;
}
