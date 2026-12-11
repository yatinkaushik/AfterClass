import { useQuery } from "@tanstack/react-query";
import { BookOpen, CalendarDays, Coffee, Inbox } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { CampusEvents } from "@/components/campus/CampusEvents";
import { CampusListings } from "@/components/campus/CampusListings";
import { CampusRequests } from "@/components/campus/CampusRequests";
import { apiFetch } from "@/lib/api";
import { useFeatures } from "@/lib/features";
import type { Profile } from "@/types/api";
import "@/styles/engagement.css";
import "@/styles/campus-hub.css";

const tabs = [
  { key: "availability", label: "Free After Class", icon: Coffee, guidance: "Post a temporary activity listing and choose friendship, dating, or either." },
  { key: "events", label: "Campus Events", icon: CalendarDays, guidance: "Browse campus events and choose whether to look for someone to attend with." },
  { key: "study", label: "Study Buddy", icon: BookOpen, guidance: "Find platonic company for studying or working on a project." },
  { key: "requests", label: "Invitations", icon: Inbox, guidance: "Review the activity and its intention before accepting or declining." },
] as const;

export function CampusHubPage() {
  const [params, setParams] = useSearchParams();
  const flags = useFeatures();
  const visible = tabs.filter(({ key }) => key === "requests" ||
    (key === "availability" ? flags.free_after_class : key === "events" ? flags.campus_events : flags.study_buddy));
  const { key: view, guidance } = visible.find(tab => tab.key === params.get("view")) ?? visible[0];
  const profile = useQuery({ queryKey: ["me"], queryFn: () => apiFetch<Profile>("/api/v1/profile/me") });
  const zone = profile.data?.campus.timezone_name;
  return <div className="campus-hub">
    <header className="campus-hub-hero">
      <div><h1>Campus Hub</h1><p>Find company for the time you have after class.</p></div>
      <div className="campus-hub-actions">
        {flags.hangouts && <Link className="interaction-button" to="/activities">Hangouts</Link>}
        {flags.campus_date_ideas && <Link className="interaction-button" to="/date-ideas">Campus Date Ideas</Link>}
      </div>
    </header>
    <nav className="campus-hub-nav" aria-label="Campus Hub sections">
      {visible.map(({ key, label, icon: Icon }) => <button type="button" className="interaction-button" aria-pressed={view === key}
        key={key} onClick={() => setParams(key === "availability" ? {} : { view: key })}>
        <Icon size={17} aria-hidden="true" /> {label}
      </button>)}
    </nav>
    <p role="status" className="text-sm text-[var(--ac-muted)]">{guidance}</p>
    {profile.data && (profile.data.is_paused || profile.data.is_incognito) && <p role="status" className="campus-hub-card">
      Your profile visibility keeps campus listings and partner discovery private. <Link className="underline" to="/profile?section=privacy">Review visibility</Link>
    </p>}
    {(view === "availability" || view === "study") && <CampusListings kind={view} key={view} zone={zone} />}
    {view === "events" && <CampusEvents zone={zone} venues={profile.data?.campus.spots_json ?? []} admin={profile.data?.is_admin ?? false} />}
    {view === "requests" && <CampusRequests zone={zone} />}
  </div>;
}
