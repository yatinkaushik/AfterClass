import { Fragment, useId, useState, type ReactNode } from "react";
import { attributeLabels } from "@/components/DiscoveryPreferences";
import { ShieldCheck } from "lucide-react";
import { SafetyModal } from "@/components/SafetyModal";
import { VoicePlayback } from "@/components/ProfileVoice";
import type { DiscoveryCard, PhotoItem, ProfilePoll } from "@/types/api";
import "@/styles/rich-profile.css";
import "@/styles/discovery-collections.css";

export type LikedItem = { type: "photo" | "prompt" | "poll"; ref: string };
type ItemActions = (item: LikedItem, label: string) => ReactNode;

export function PhotoCaption({ photo }: { photo: PhotoItem }) {
  return <>{photo.prompt && <strong>{photo.prompt}</strong>}{photo.caption && <p>{photo.caption}</p>}</>;
}

function ProfilePollView({ poll, actions }: { poll: ProfilePoll; actions?: ItemActions }) {
  const [choice, setChoice] = useState<number>();
  const group = useId();
  return <section className="rich-story">
    <fieldset className="rich-poll">
      <legend className="font-bold">{poll.question}</legend>
      {poll.answers.map((answer, index) => <label className="ac-control rounded-xl" key={answer}>
        <input type="radio" name={group} checked={choice === index} onChange={() => setChoice(index)} />
        {answer}
      </label>)}
    </fieldset>
    {actions && <p className="like-meta">Share your choice by sending a like or note.</p>}
    {choice !== undefined && actions?.({ type: "poll", ref: `${poll.id}:${choice}` }, "poll response")}
  </section>;
}

export const intentLabels: Record<string, string> = {
  dating: "Dating", friends: "Friendship", activity_partner: "Activity partners", open_to_anything: "Open to anything",
};
export function ProfileDetails({ card, children, showCompatibility = true, skipPhotoId, actions, onReportVoice }: {
  card: DiscoveryCard; children?: ReactNode; showCompatibility?: boolean; skipPhotoId?: string;
  actions?: ItemActions; onReportVoice?: (id: string) => void;
}) {
  const [voiceReport, setVoiceReport] = useState<string>();
  const photos = card.photos.filter(photo => photo.id !== skipPhotoId);

  function photoStory(photo: PhotoItem) {
    const index = card.photos.indexOf(photo) + 1;
    return <figure className="rich-story">
      <img src={photo.url} alt={`${card.display_name}, photo ${index} of ${card.photos.length}`}
        loading={index === 1 ? "eager" : "lazy"} decoding="async" />
      {(photo.caption || photo.prompt) && <figcaption><PhotoCaption photo={photo} /></figcaption>}
      {actions?.({ type: "photo", ref: photo.id }, `photo ${index}`)}
    </figure>;
  }
  return (
    <div className="rich-profile">
      {!skipPhotoId && photos[0] && photoStory(photos[0])}
      {card.photo_verified && <p className="profile-verified"><ShieldCheck size={17} aria-hidden="true" /> Photo checked by campus moderation</p>}
      <p className="like-meta">{[card.pronouns, card.campus_name, card.department, card.degree_level, card.graduation_year].filter(Boolean).join(" · ")}</p>
      {card.intent && <p className="like-meta">Looking for <strong>{intentLabels[card.intent]?.toLowerCase()}</strong></p>}
      {!!Object.keys(card.attributes ?? {}).length && <dl className="discovery-attribute-list">
        {Object.entries(card.attributes ?? {}).map(([key, values]) => <div key={key}>
          <dt>{attributeLabels[key]}</dt><dd>{values.join(", ")}</dd>
        </div>)}
      </dl>}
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
      {card.prompts.map((prompt, index) => {
        const photo = photos[index + (skipPhotoId ? 0 : 1)];
        return <Fragment key={index}>
          <section className="rich-story rich-story--written">
            <h3>{prompt.question}</h3><p>{prompt.answer}</p>
            {actions?.({ type: "prompt", ref: prompt.question }, prompt.question)}
          </section>
          {photo && photoStory(photo)}
        </Fragment>;
      })}
      {photos.slice(card.prompts.length + (skipPhotoId ? 0 : 1)).map(photo =>
        <Fragment key={photo.id}>{photoStory(photo)}</Fragment>)}
      {card.poll && <ProfilePollView key={card.poll.id} poll={card.poll} actions={actions} />}
      {card.voice && <section className="rich-story">
        <h3>Voice prompt <span className="like-meta">· {Math.ceil(card.voice.duration_ms / 1000)} sec</span></h3>
        <VoicePlayback key={card.voice.id} url={card.voice.url} />
        {showCompatibility && <button type="button" className="interaction-button mt-2"
          onClick={() => (onReportVoice ?? setVoiceReport)(card.voice!.id)}>Report voice prompt</button>}
      </section>}
      {card.music_taste && (card.music_taste.anthem || card.music_taste.artists.length > 0 || card.music_taste.genres.length > 0) &&
        <section><h3>Music</h3><p>{[card.music_taste.anthem, ...card.music_taste.artists, ...card.music_taste.genres].filter(Boolean).join(" · ")}</p></section>}
      {card.daily_answer && <section className="like-prompt"><h3>{card.daily_answer.question}</h3><p>{card.daily_answer.answer}</p></section>}
      {children}
      {voiceReport && <SafetyModal targetUserId={card.user_id} targetName={card.display_name} voiceId={voiceReport}
        onClose={() => setVoiceReport(undefined)} />}
    </div>
  );
}
