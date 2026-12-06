import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, BarChart3, Camera, Clock3, ExternalLink, MapPin, MessageCircle, Music2, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useVisibleDeadline } from "@/hooks/useVisibleDeadline";
import { audiences, momentsPath, type Kind, type MomentItem, type Page } from "./types";
import type { MomentContext } from "@/types/api";
import "@/styles/moments.css";

export const momentKinds = {
  text: { name: "Text", icon: MessageCircle }, photo: { name: "Photo", icon: Camera }, poll: { name: "Poll", icon: BarChart3 },
  music: { name: "Music", icon: Music2 }, activity: { name: "Campus activity", icon: MapPin },
};

function when(timestamp: string, unit: "ago" | "left") {
  const mins = Math.max(0, Math.floor((unit === "ago" ? Date.now() - Date.parse(timestamp) : Date.parse(timestamp) - Date.now()) / 60_000));
  if (mins < 1) return unit === "ago" ? "Just now" : "Less than a minute left";
  return (mins >= 60 ? Math.floor(mins / 60) + "h" : mins + "m") + " " + unit;
}

export function MomentPhoto({ photo }: { photo: string }) {
  const [failed, setFailed] = useState(false);
  return failed ? <div className="mom-photo-placeholder"><Camera aria-hidden="true" size={18} /> Photo unavailable</div>
    : <img className="mom-photo" src={photo} loading="lazy" decoding="async" alt="Photo shared in this Moment"
      onError={() => setFailed(true)} />;
}

function Avatar({ moment }: { moment: MomentItem }) {
  const [failed, setFailed] = useState(false);
  return <span className="mom-avatar" aria-hidden="true">
    {moment.author.avatar && !failed
      ? <img src={moment.author.avatar} loading="lazy" decoding="async" alt="" onError={() => setFailed(true)} />
      : moment.author.name.slice(0, 1).toUpperCase()}
  </span>;
}

export function MomentMeta({ moment }: { moment: MomentItem }) {
  const Icon = momentKinds[moment.kind].icon;
  return <header className="mom-meta">
    <Avatar key={moment.id + (moment.author.avatar ?? "")} moment={moment} />
    <div className="mom-author"><strong>{moment.author.name}</strong>
      <time dateTime={moment.created_at}>{when(moment.created_at, "ago")}</time>
    </div>
    <span className="mom-kind" data-kind={moment.kind}><Icon size={15} aria-hidden="true" /> {moment.category}</span>
  </header>;
}

export function MomentContent({ kind, text, content, photo, detailed = false }: {
  kind: Kind; text: string; content: MomentItem["content"]; photo?: string | null; detailed?: boolean;
}) {
  const campusView = content.activity === "Study together" ? "study"
    : content.activity === "Campus festival" || content.activity === "Workshop" ? "events" : "availability";
  return <div className="mom-content">
    {photo && <MomentPhoto key={photo} photo={photo} />}
    {kind === "music" && <div className="mom-music">
      <span className="mom-symbol" data-kind="music"><Music2 size={23} aria-hidden="true" /></span>
      <div><strong>{content.track}</strong><p>{content.artist}{content.album && " · " + content.album}</p></div>
      {content.link && detailed && <a className="interaction-button" href={content.link} target="_blank" rel="noopener noreferrer">
        Open track <ExternalLink size={15} aria-hidden="true" /><span className="sr-only"> (new tab)</span>
      </a>}
    </div>}
    {kind === "activity" && <div className="mom-activity"><MapPin size={17} aria-hidden="true" /><strong>{content.activity}</strong></div>}
    {text && <p className={kind === "text" || kind === "poll" ? "mom-thought" : "mom-caption"}>{text}</p>}
    {detailed && kind === "activity" && <Link className="mom-link" to={"/campus?view=" + campusView}>Explore Campus Hub <ArrowRight size={15} /></Link>}
  </div>;
}

export function MomentCard({ moment, open }: { moment: MomentItem; open: () => void }) {
  return <article className="mom-card" data-kind={moment.kind}>
    <MomentMeta moment={moment} />
    <MomentContent kind={moment.kind} text={moment.text} content={moment.content} photo={moment.photo} />
    {moment.kind === "poll" && <p className="mom-subtle">{moment.options.length} options · {moment.my_vote === null ? "Vote to see results" : "Voted"}</p>}
    {moment.shared.length > 0 && <p className="mom-shared">You both like {moment.shared.join(", ")}</p>}
    <footer className="mom-card-footer">
      <span className="mom-subtle"><Clock3 size={14} aria-hidden="true" /> {when(moment.expires_at, "left")}</span>
      {moment.mine && <span className="mom-subtle">{audiences[moment.audience].label}</span>}
      <button type="button" aria-label={"Open " + moment.author.name + "'s " + momentKinds[moment.kind].name.toLowerCase() + " Moment"}
        className="interaction-button" onClick={open}>Open <ArrowRight size={16} aria-hidden="true" /></button>
    </footer>
  </article>;
}

export function MomentPreviewStrip() {
  const client = useQueryClient();
  const preview = useQuery({ queryKey: ["moments", "preview"], queryFn: ({ signal }) => apiFetch<Page>(momentsPath + "?preview=true", { signal }) });
  const rows = preview.data?.items ?? [];
  const now = useVisibleDeadline(rows.map(row => row.expires_at), () => void client.resetQueries({ queryKey: ["moments", "preview"] }));
  const visible = rows.filter(row => Date.parse(row.expires_at) > now);
  return <section className="mom-strip" aria-label="Campus Moments preview">
    <Link to="/moments" className="mom-strip-entry">
      <span className="mom-symbol" data-kind="text"><Sparkles size={19} aria-hidden="true" /></span>
      <span><strong>Campus Moments</strong><small>What’s happening after class</small></span>
      <ArrowRight size={17} aria-hidden="true" />
    </Link>
    {visible.length > 0 && <div className="mom-strip-items">
      {visible.map(item => {
        const Icon = momentKinds[item.kind].icon;
        return <Link to={"/moments?open=" + item.id} key={item.id} aria-label={item.author.name + " · " + momentKinds[item.kind].name + " Moment"}>
          <Icon size={15} aria-hidden="true" />
          <span>{item.author.name}</span>
        </Link>;
      })}
    </div>}
  </section>;
}

export function MomentContextLink({ context }: { context: MomentContext }) {
  const now = useVisibleDeadline([context.expires_at]);
  return context.id && context.expires_at && Date.parse(context.expires_at) > now
    ? <Link className="chat-quote mom-context" to={"/moments?open=" + context.id}><Sparkles size={14} aria-hidden="true" /> View Campus Moment</Link>
    : <p className="chat-quote mom-context">Moment unavailable</p>;
}
