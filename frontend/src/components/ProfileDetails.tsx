import { useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { DiscoveryCard } from "@/types/api";

export const intentLabels: Record<string, string> = {
  dating: "Dating", friends: "Friendship", activity_partner: "Activity partners", open_to_anything: "Open to anything",
};
export function ProfileDetails({ card, children, showCompatibility = true }: {
  card: DiscoveryCard; children?: ReactNode; showCompatibility?: boolean;
}) {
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
      {showCompatibility && card.compatibility_reasons.length > 0 && <section><h3>What you have in common</h3>
        <ul className="like-reasons">{card.compatibility_reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
        {!!card.shared_interests?.length && <div className="like-tags" aria-label="Shared interests">
          {card.shared_interests.map((interest) => <span key={interest}>{interest}</span>)}
        </div>}
      </section>}
      {!!card.interests.length && <section><h3>Interests</h3><div className="like-tags">
        {card.interests.map((interest, index) => <span key={index}>{interest}</span>)}
      </div></section>}
      {card.prompts.map((prompt, index) => <section key={index} className="like-prompt">
        <h3>{prompt.question}</h3><p>{prompt.answer}</p>
      </section>)}
      {card.music_taste && (card.music_taste.anthem || card.music_taste.artists.length > 0 || card.music_taste.genres.length > 0) &&
        <section><h3>Music</h3><p>{[card.music_taste.anthem, ...card.music_taste.artists, ...card.music_taste.genres].filter(Boolean).join(" · ")}</p></section>}
      {card.daily_answer && <section className="like-prompt"><h3>{card.daily_answer.question}</h3><p>{card.daily_answer.answer}</p></section>}
      {children}
    </>
  );
}
