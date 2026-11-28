import { useRef, useState } from "react";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Heart, MessageCircle, UserRound } from "lucide-react";
import { Link } from "react-router-dom";
import { BrandMark } from "@/components/BrandMark";
import { InteractionDialog } from "@/components/InteractionDialog";
import { MatchReveal } from "@/components/MatchReveal";
import { apiFetch } from "@/lib/api";
import type { LikeCard, Profile } from "@/types/api";
import "@/styles/likes.css";

const categories = [
  { label: "Incoming", endpoint: "likes-received", title: "No incoming likes yet", copy: "New likes and notes from people on campus will appear here." },
  { label: "Outgoing", endpoint: "likes-sent", title: "No outgoing likes", copy: "When you like a profile, photo, or prompt, you can find it here until you match." },
  { label: "Matches", endpoint: "likes-matched", title: "No matches yet", copy: "When you and another student like each other, you can start a conversation here." },
] as const;
type Category = typeof categories[number]["label"];
type Action = "like" | "pass" | "withdraw";
type Reply = { matched: boolean; new_match: boolean; match_id: number | null };

const intentLabels: Record<string, string> = {
  dating: "Dating", friends: "Friendship", activity_partner: "Activity partners", open_to_anything: "Open to anything",
};
const discovery = "/api/v1/discovery";

function InteractionContext({ card, category, me, detailed = false }: {
  card: LikeCard; category: Category; me?: Profile; detailed?: boolean;
}) {
  const sent = category === "Outgoing";
  const owner = sent ? card : me;
  const photo = owner?.photos.find((item) => item.id === card.liked_item_ref);
  const prompt = owner?.prompts.find((item) => item.question === card.liked_item_ref);
  return (
    <div className="like-context">
      {card.liked_item_type === "photo" && (
        <div className="like-item">
          {photo && <img src={photo.thumb_url || photo.url} alt="Liked photo" />}
          <p>{sent ? "You liked a photo" : "Liked one of your photos"}
            {owner && !photo && detailed && <small>Photo unavailable</small>}
          </p>
        </div>
      )}
      {card.liked_item_type === "prompt" && (
        <div className="like-item"><p>{sent ? "You liked a prompt" : "Liked one of your prompts"}
          {prompt && <small>{prompt.question}{detailed && <><br />{prompt.answer}</>}</small>}
          {owner && !prompt && detailed && <small>Prompt unavailable</small>}
        </p></div>
      )}
      {card.liked_you_note && (
        <blockquote>
          <span>{sent ? "Sent " : ""}{card.interaction_kind === "super_note" ? "Super Note" : "Compliment"}</span>
          {card.liked_you_note}
        </blockquote>
      )}
    </div>
  );
}

function ProfileDetails({ card, category, me }: { card: LikeCard; category: Category; me?: Profile }) {
  const [index, setIndex] = useState(0);
  const photo = card.photos[index];
  return (
    <>
      {photo && <div className="interaction-gallery">
        <img src={photo.url} alt={`${card.display_name}, photo ${index + 1} of ${card.photos.length}`} />
        {card.photos.length > 1 && <div className="interaction-photo-controls">
          <button type="button" className="interaction-icon" aria-label="Previous photo" disabled={index === 0}
            onClick={() => setIndex(index - 1)}><ChevronLeft size={22} /></button>
          <span aria-live="polite">{index + 1} / {card.photos.length}</span>
          <button type="button" className="interaction-icon" aria-label="Next photo" disabled={index === card.photos.length - 1}
            onClick={() => setIndex(index + 1)}><ChevronRight size={22} /></button>
        </div>}
      </div>}
      <p className="like-meta">{[card.pronouns, card.campus_name, card.department, card.degree_level, card.graduation_year].filter(Boolean).join(" · ")}</p>
      <p className="like-meta">Looking for <strong>{intentLabels[card.intent]?.toLowerCase() ?? "connections"}</strong></p>
      {card.bio && <section><h3>About</h3><p>{card.bio}</p></section>}
      <section><h3>What you have in common</h3>
        <ul className="like-reasons">{card.compatibility_reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
        {!!card.shared_interests?.length && <div className="like-tags" aria-label="Shared interests">
          {card.shared_interests.map((interest) => <span key={interest}>{interest}</span>)}
        </div>}
      </section>
      {!!card.interests.length && <section><h3>Interests</h3><div className="like-tags">
        {card.interests.map((interest, index) => <span key={index}>{interest}</span>)}
      </div></section>}
      {card.prompts.map((prompt, index) => <section key={index} className="like-prompt">
        <h3>{prompt.question}</h3><p>{prompt.answer}</p>
      </section>)}
      <InteractionContext card={card} category={category} me={me} detailed />
    </>
  );
}

export function LikesPage() {
  const [selected, setSelected] = useState(0);
  const [openedId, setOpenedId] = useState<number>();
  const [reveal, setReveal] = useState<{ card: LikeCard; matchId: number }>();
  const [actionError, setActionError] = useState("");
  const queryClient = useQueryClient();
  const actionLock = useRef(false);
  const queries = useQueries({ queries: categories.map(({ endpoint }) => ({
    queryKey: ["likes", endpoint],
    queryFn: () => apiFetch<LikeCard[]>(`${discovery}/${endpoint}`),
  })) });
  const { data: me } = useQuery({
    queryKey: ["me"], queryFn: () => apiFetch<Profile>("/api/v1/profile/me"),
  });
  const category = categories[selected];
  const query = queries[selected];
  const opened = query.data?.find((card) => card.user_id === openedId);
  const unread = queries[0].data?.filter((card) => card.unread).length ?? 0;

  const respond = useMutation({
    mutationFn: async ({ card, action }: { card: LikeCard; action: Action }) => {
      if (action === "withdraw") {
        await apiFetch(`${discovery}/likes-sent/${card.user_id}`, { method: "DELETE" });
        return null;
      }
      return apiFetch<Reply>(`${discovery}/swipe`, {
        method: "POST",
        body: JSON.stringify({ target_user_id: card.user_id, action, require_incoming: true }),
      });
    },
    onMutate: () => setActionError(""),
    onSuccess: (result, { card }) => {
      setOpenedId(undefined);
      queryClient.setQueryData<LikeCard[]>(["likes", category.endpoint],
        (cards) => cards?.filter((entry) => entry.user_id !== card.user_id));
      if (result?.new_match && result.match_id) setReveal({ card, matchId: result.match_id });
      else if (result?.matched) setSelected(2);
    },
    onError: (error) => setActionError(error.message),
    onSettled: () => {
      actionLock.current = false;
      for (const key of ["likes", "discovery", "matches"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });

  async function open(card: LikeCard) {
    setActionError("");
    setOpenedId(card.user_id);
    if (!card.unread) return;
    try {
      await apiFetch(`${discovery}/likes-received/${card.user_id}/seen`, { method: "POST" });
      await queryClient.invalidateQueries({ queryKey: ["likes", "likes-received"] });
    } catch {
      setActionError("Couldn't mark this like as read. Open the profile again to retry.");
    }
  }

  function act(card: LikeCard, action: Action) {
    if (actionLock.current) return;
    actionLock.current = true;
    respond.mutate({ card, action });
  }

  function actions(card: LikeCard) {
    if (category.label === "Incoming") return (
      <div className="like-actions">
        <button className="interaction-button" onClick={() => act(card, "pass")} disabled={respond.isPending}>Pass</button>
        {me?.is_paused ? <Link className="interaction-button" to="/profile">Resume in Profile</Link> :
          <button className="interaction-button primary" onClick={() => act(card, "like")} disabled={respond.isPending}>
            <Heart size={16} aria-hidden="true" /> Like back
          </button>}

      </div>
    );
    if (category.label === "Outgoing") return (
      <button className="interaction-button" onClick={() => act(card, "withdraw")} disabled={respond.isPending}>Withdraw like</button>
    );
    return card.match_id && (
      <Link className="interaction-button primary" to={`/chat/${card.match_id}`}>
        <MessageCircle size={17} aria-hidden="true" /> Open conversation
      </Link>
    );
  }

  return (
    <div className="likes-page">
      <header className="likes-heading">
        <BrandMark className="likes-brand" />
        <h1>Likes</h1>
        <p>See who liked you and find your mutual matches.</p>
      </header>
      <nav className="likes-categories" aria-label="Like categories">
        {categories.map(({ label }, index) => (
          <button key={label} aria-pressed={selected === index} disabled={respond.isPending}
            onClick={() => { setSelected(index); setOpenedId(undefined); setActionError(""); }}>
            {label}{index === 0 && unread > 0 && <span aria-label={`${unread} unread`}>{unread}</span>}
          </button>
        ))}
      </nav>
      {actionError && !opened && <p className="like-error" role="alert">{actionError}</p>}
      {query.isPending ? <p className="likes-state" role="status">Loading {category.label.toLowerCase()}…</p>
        : query.isError ? <div className="likes-state">
          <p role="alert">Couldn't load {category.label.toLowerCase()}.</p>
          <button className="interaction-button" onClick={() => void query.refetch()}>Try again</button>
        </div> : !query.data.length ? <div className="likes-state">
          <Heart size={28} aria-hidden="true" />
          <h2>{category.title}</h2><p>{category.copy}</p>
          <Link className="interaction-button" to="/discover">Go to Discovery</Link>
        </div> : <div className="likes-grid">
          {query.data.map((card) => (
            <article className="like-card" key={card.user_id}>
              <button type="button" className="like-portrait" aria-label={`View ${card.display_name}'s profile`}
                aria-describedby={card.unread ? `like-unread-${card.user_id}` : undefined}
                onClick={() => void open(card)}>
                {card.photos[0] ? <img src={card.photos[0].url} alt="" /> : <UserRound size={42} aria-hidden="true" />}
                <span className="like-portrait-label">
                  {card.unread && <span className="like-new" id={`like-unread-${card.user_id}`}>New like</span>}
                  <span className="like-name">{card.display_name}, {card.age}</span>
                  <span className="like-campus">{card.department ?? card.campus_name}</span>
                </span>
              </button>
              <div className="like-card-body">
                <InteractionContext card={card} category={category.label} me={me} />
                {actions(card)}
              </div>
            </article>
          ))}
        </div>}
      {opened && <InteractionDialog title={`${opened.display_name}, ${opened.age}`}
        onClose={() => { setOpenedId(undefined); setActionError(""); }} closeable={!respond.isPending}>
        <ProfileDetails key={opened.user_id} card={opened} category={category.label} me={me} />
        {actionError && <p className="like-error" role="alert">{actionError}</p>}
        {actions(opened)}
      </InteractionDialog>}
      {reveal && <MatchReveal {...reveal} onClose={() => setReveal(undefined)} />}
    </div>
  );
}
