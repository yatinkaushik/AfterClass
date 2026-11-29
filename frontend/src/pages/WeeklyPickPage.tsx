import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Heart, Sparkles, UserRound } from "lucide-react";
import { Link } from "react-router-dom";
import { BrandMark } from "@/components/BrandMark";
import { InteractionDialog } from "@/components/InteractionDialog";
import { MatchReveal } from "@/components/MatchReveal";
import { intentLabels, ProfileDetails } from "@/components/ProfileDetails";
import { apiFetch } from "@/lib/api";
import { campusTime } from "@/lib/campusTime";
import type { DiscoveryCard } from "@/types/api";
import "@/styles/campus-experiences.css";

type Pick = {
  week_start: string;
  next_refresh_at: string;
  card: DiscoveryCard | null;
  decision: "like" | "pass" | null;
  reason: string | null;
};

export function WeeklyPickPage() {
  const client = useQueryClient();
  const [openedId, setOpenedId] = useState<number>();
  const lock = useRef(false);
  const [reveal, setReveal] = useState<{ card: DiscoveryCard; matchId: number }>();
  const pick = useQuery({
    queryKey: ["weekly-pick"],
    queryFn: () => apiFetch<Pick>("/api/v1/discovery/weekly-pick"),
    refetchInterval: 60_000,
  });
  const nextRefresh = pick.data?.next_refresh_at;
  useEffect(() => {
    if (!nextRefresh) return;
    const timer = window.setTimeout(() => void client.invalidateQueries({ queryKey: ["weekly-pick"] }),
      Math.max(0, Date.parse(nextRefresh) - Date.now() + 250));
    return () => window.clearTimeout(timer);
  }, [nextRefresh, client]);

  const response = useMutation({
    mutationFn: ({ card, action, week }: { card: DiscoveryCard; action: "like" | "pass"; week: string }) =>
      apiFetch<{ matched: boolean; new_match: boolean; match_id: number | null }>("/api/v1/discovery/swipe", {
        method: "POST", body: JSON.stringify({ target_user_id: card.user_id, action, weekly_period: week }),
      }),
    onSuccess: (result, { card, action }) => {
      setOpenedId(undefined);
      client.setQueryData<Pick>(["weekly-pick"], (current) => current && ({ ...current, card: null, decision: action }));
      if (result.new_match && result.match_id) setReveal({ card, matchId: result.match_id });
    },
    onSettled: async () => {
      await Promise.all(["weekly-pick", "matches", "likes", "discovery"].map((key) =>
        client.invalidateQueries({ queryKey: [key] })));
      lock.current = false;
    },
  });

  const card = pick.data?.card;
  const open = card && openedId === card.user_id;
  function respond(action: "like" | "pass") {
    if (!card || !pick.data || lock.current) return;
    lock.current = true;
    response.mutate({ card, action, week: pick.data.week_start });
  }

  function actions() {
    return <div className="like-actions">
      <button className="interaction-button" disabled={response.isPending} onClick={() => respond("pass")}>Pass</button>
      <button className="interaction-button primary" disabled={response.isPending} onClick={() => respond("like")}>
        <Heart size={17} aria-hidden="true" /> Like
      </button>
    </div>;
  }

  return <div className="campus-feature">
    <Link to="/discover" className="campus-back"><ArrowLeft size={18} aria-hidden="true" /> Discovery</Link>
    <header className="campus-heading">
      <BrandMark />
      <h1>Weekly Pick</h1>
      <p>A campus recommendation based on what you’re looking for and what you have in common.</p>
    </header>
    {nextRefresh && <p className="weekly-refresh"><Sparkles size={16} aria-hidden="true" />
      Next refresh <time dateTime={nextRefresh}>{campusTime(nextRefresh)}</time></p>}
    {response.error && !open && <p className="campus-error" role="alert">{response.error.message}</p>}
    {pick.isPending ? <p className="campus-state" role="status">Loading your Weekly Pick…</p>
      : pick.isError ? <div className="campus-state">
        <p role="alert">Couldn’t load your Weekly Pick.</p>
        <button className="interaction-button" onClick={() => void pick.refetch()}>Try again</button>
      </div> : !card ? <div className="campus-state">
        <h2>{pick.data.decision ? (pick.data.decision === "like" ? "Like sent" : "You passed on this pick") : "No suitable pick right now"}</h2>
        <p>{pick.data.decision ? "You can keep meeting people in Discovery." : "Check back as more profiles become available."}</p>
        <Link className="interaction-button" to="/discover">Go to Discovery</Link>
      </div> : <article className="weekly-card">
        <div className="weekly-portrait">
          {card.photos[0] ? <img src={card.photos[0].url} alt={card.display_name} /> : <UserRound size={54} aria-hidden="true" />}
        </div>
        <div className="weekly-summary">
          <h2>{card.display_name}, {card.age}</h2>
          <p className="campus-muted">{[card.campus_name, card.department].filter(Boolean).join(" · ")}</p>
          <p className="weekly-intent">{intentLabels[card.intent] ?? "Open to connecting"}</p>
          <h3>Why this pick</h3>
          <p>{pick.data.reason}</p>
          <ul className="like-reasons">{card.compatibility_reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
          {!!card.shared_interests?.length && <div className="like-tags" aria-label="Shared interests">
            {card.shared_interests.map((interest) => <span key={interest}>{interest}</span>)}
          </div>}
          <button className="interaction-button" disabled={response.isPending} onClick={() => setOpenedId(card.user_id)}>View profile</button>
          {actions()}
        </div>
      </article>}
    {open && card && <InteractionDialog title={`${card.display_name}, ${card.age}`}
      onClose={() => setOpenedId(undefined)} closeable={!response.isPending}>
      <ProfileDetails key={card.user_id} card={card} />
      {response.error && <p className="campus-error" role="alert">{response.error.message}</p>}
      {actions()}
    </InteractionDialog>}
    {reveal && <MatchReveal {...reveal} onClose={() => setReveal(undefined)} />}
  </div>;
}
