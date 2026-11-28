import { useQuery } from "@tanstack/react-query";
import { Heart, UserRound } from "lucide-react";
import { Link } from "react-router-dom";
import { BrandMark } from "@/components/BrandMark";
import { InteractionDialog } from "@/components/InteractionDialog";
import { apiFetch } from "@/lib/api";
import type { DiscoveryCard, Profile } from "@/types/api";
import "@/styles/likes.css";

export function MatchReveal({ card, matchId, onClose }: {
  card: DiscoveryCard;
  matchId: number;
  onClose: () => void;
}) {
  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: () => apiFetch<Profile>("/api/v1/profile/me"),
  });

  return (
    <InteractionDialog title="It's a match!" onClose={onClose}>
      <div className="match-reveal">
        <BrandMark />
        <div className="match-portraits">
          {[{ name: me?.display_name ?? "You", url: me?.photos[0]?.url },
            { name: card.display_name, url: card.photos[0]?.url }].map(({ name, url }, index) => (
            <figure key={index}>
              <div>{url ? <img src={url} alt="" /> : <UserRound aria-hidden="true" />}</div>
              <figcaption>{name}</figcaption>
            </figure>
          ))}
          <span className="match-heart"><Heart size={22} fill="currentColor" aria-hidden="true" /></span>
        </div>
        <p>You and <strong>{card.display_name}</strong> liked each other.</p>
        <Link className="interaction-button primary" to={`/chat/${matchId}`}>Start Conversation</Link>
        <Link className="interaction-button" to="/discover" onClick={onClose}>Continue Discovering</Link>
      </div>
    </InteractionDialog>
  );
}
