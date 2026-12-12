import { useEffect, useRef } from "react";
import { NavLink, Outlet, useLocation, useMatch, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  EyeOff,
  Flame,
  Heart,
  LogOut,
  MessageCircle,
  Moon,
  Sun,
  ShieldCheck,
  Sparkles,
  User as UserIcon,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { clearMomentDrafts } from "@/lib/momentDrafts";
import "@/styles/likes.css";
import { BrandMark } from "@/components/BrandMark";
import { useRealtimeSocket } from "@/hooks/useWebSocket";
import { useAuthStore } from "@/stores/authStore";
import type { Profile } from "@/types/api";

const pageTitles: Record<string, string> = {
  "/discover": "Discover", "/likes": "Likes", "/secret-crush": "Secret Crush", "/chat": "Chats", "/profile": "Your profile",
  "/activities": "Campus Hangouts", "/campus": "Campus Hub", "/double-dates": "Double Dates", "/moments": "Campus Moments",
  "/music": "Music after class", "/date-experiences": "Date experiences", "/date-ideas": "Campus Date Ideas",
  "/daily-question": "Daily Question", "/weekly-pick": "Weekly Pick", "/blind-match": "Blind Match",
  "/notifications": "Notifications", "/admin": "Campus Moderation",
};

export function AppLayout() {
  const realtime = useRealtimeSocket();
  const inConversation = Boolean(useMatch("/chat/:matchId"));
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const theme = useAuthStore((s) => s.theme);
  const toggleTheme = useAuthStore((s) => s.toggleTheme);
  const ThemeIcon = theme === "dark" ? Sun : Moon;
  const logout = useAuthStore((s) => s.logout);
  const main = useRef<HTMLElement>(null);
  const previousPage = useRef(pathname);

  useEffect(() => {
    const title = inConversation ? "Conversation" : pageTitles[pathname];
    document.title = title ? `${title} · AfterClass` : "AfterClass";
    if (previousPage.current !== pathname && !inConversation) {
      main.current?.focus({ preventScroll: true });
    }
    previousPage.current = pathname;
    return () => { document.title = "AfterClass"; };
  }, [pathname, inConversation]);

  const { data: profile } = useQuery({
    queryKey: ["me"],
    queryFn: () => apiFetch<Profile>("/api/v1/profile/me"),
  });
  const userId = profile?.user_id;
  useEffect(() => { if (userId) clearMomentDrafts(userId); }, [userId]);

  const { data: indicators } = useQuery({
    queryKey: ["notifications", "indicators"],
    queryFn: ({ signal }) => apiFetch<Record<string, boolean | number>>("/api/v1/notifications/indicators", { signal }),
    staleTime: 0,
  });
  const client = useQueryClient();
  const section = pathname.slice(1);
  const visibleUpdate = indicators?.[section] === true;
  useEffect(() => {
    if (!visibleUpdate || !["discover", "secret-crush"].includes(section)) return;
    function acknowledge() {
      if (document.hidden) return;
      void apiFetch("/api/v1/notifications/seen/" + section, { method: "POST" })
        .then(() => client.invalidateQueries({ queryKey: ["notifications"] })).catch(() => {});
    }
    acknowledge();
    document.addEventListener("visibilitychange", acknowledge);
    return () => document.removeEventListener("visibilitychange", acknowledge);
  }, [section, visibleUpdate, client]);
  function badge(to: string) {
    const count = indicators?.[to.slice(1)];
    if (!count) return null;
    return <span className="ac-tab-badge" aria-hidden="true">
      {typeof count === "number" && (count > 99 ? "99+" : count)}
    </span>;
  }
  const navItems = [
    { to: "/discover", label: "Discover", icon: Flame },
    { to: "/likes", label: "Likes", icon: Heart },
    { to: "/secret-crush", label: "Secret Crush", icon: Sparkles },
    { to: "/chat", label: "Chats", icon: MessageCircle },
    { to: "/profile", label: "Profile", icon: UserIcon },
  ];

  return (
    <div className="ac-app-shell min-h-screen bg-[var(--ac-bg)] text-[var(--ac-text)]">
      <a className="ac-skip-link" href="#app-content">Skip to content</a>
      {/* Desktop Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col overflow-y-auto border-r border-[var(--ac-border)] bg-[var(--ac-surface)] px-4 py-6 lg:flex">
        <div className="px-2">
          <div className="flex items-center gap-2.5">
            <BrandMark />
            <div>
              <span className="text-lg font-bold tracking-tight text-[var(--ac-text)]">AfterClass</span>
              <p className="text-[10px] font-medium tracking-wide text-[var(--ac-muted)]">
                Something more than attendance.
              </p>
            </div>
          </div>
          {profile && (
            <div className="mt-4 flex flex-wrap items-center gap-1.5">
              <span className="inline-flex items-center rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-[var(--ac-text)]">
                {profile.campus.short_name} Verified
              </span>
              {profile.is_incognito && (
                <span className="inline-flex items-center gap-1 rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-0.5 text-[11px] font-medium text-[var(--ac-lavender)]">
                  <EyeOff className="h-3 w-3" /> Incognito
                </span>
              )}
            </div>
          )}
        </div>

        <nav aria-label="Main navigation" className="ac-primary-nav mt-7 flex-1 space-y-1">
          {navItems.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              aria-label={label}
              aria-description={indicators?.[to.slice(1)] ? (typeof indicators[to.slice(1)] === "number"
                ? `${Number(indicators[to.slice(1)]) > 99 ? "99+" : indicators[to.slice(1)]} unread` : "New update") : undefined}
              to={to}
              className={({ isActive }) =>
                `flex min-h-11 items-center gap-3 rounded-2xl px-3.5 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? "bg-[var(--ac-surface-2)] text-[var(--ac-rose-ink)] ring-1 ring-[var(--ac-border)]"
                    : "text-[var(--ac-muted)] hover:bg-[var(--ac-surface-2)] hover:text-[var(--ac-text)]"
                }`
              }
            >
              <span className="relative"><Icon className="h-4 w-4" />{badge(to)}</span>
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-[var(--ac-border)] pt-4">
          {profile?.is_admin && (
            <NavLink to="/admin" className="flex items-center gap-3 px-3.5 py-2.5 text-sm text-[var(--ac-text)]">
              <ShieldCheck className="h-4 w-4" /> Admin
            </NavLink>
          )}
          <button
            onClick={() => {
              logout();
              navigate("/");
            }}
            className="flex w-full items-center gap-3 rounded-2xl px-3.5 py-2.5 text-sm font-medium text-[var(--ac-muted)] transition hover:bg-[var(--ac-surface-2)] hover:text-[var(--ac-rose-ink)]"
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className={`flex min-h-screen min-w-0 flex-col lg:pl-64 ${inConversation ? "" : "pb-[var(--ac-mobile-nav)] lg:pb-0"}`}>
        <header className={`${inConversation ? "hidden md:flex" : "flex"} ac-app-header sticky top-0 z-20 items-center justify-between border-b border-[var(--ac-border)] px-4 py-2 md:px-8`}>
          <div className="flex items-center gap-2 lg:hidden">
            <BrandMark className="h-8 w-8" />
            <span className="font-bold text-[var(--ac-text)]">AfterClass</span>
          </div>
          <div className="hidden text-xs text-[var(--ac-muted)] lg:block">
            {profile ? (
              <span>
                Signed in as <strong className="text-[var(--ac-text)]">{profile.display_name}</strong> ·{" "}
                {profile.campus.name}
              </span>
            ) : (
              "Loading campus session..."
            )}
          </div>

          <div className="relative flex items-center gap-2">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
              className="ac-control grid size-11 place-items-center rounded-xl"
            >
              <ThemeIcon className="size-4" />
            </button>
            {profile?.is_admin && (
              <NavLink to="/admin" aria-label="Admin" className="grid size-11 place-items-center rounded-xl lg:hidden">
                <ShieldCheck className="h-5 w-5" />
              </NavLink>
            )}
          </div>
        </header>

        <main id="app-content" ref={main} tabIndex={-1} className="mx-auto w-full min-w-0 max-w-5xl flex-1 p-4 md:p-8">
          <Outlet context={realtime} />
        </main>
      </div>

      {/* Mobile Bottom Nav */}
      <nav aria-label="Main navigation" className={`${inConversation ? "!hidden" : ""} ac-primary-nav ac-bottom-nav fixed inset-x-0 bottom-0 z-30 grid h-[var(--ac-mobile-nav)] grid-cols-5 border-t border-[var(--ac-border)] px-2 pb-[env(safe-area-inset-bottom)] lg:hidden`}>
        {navItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
              aria-label={label}
              aria-description={indicators?.[to.slice(1)] ? (typeof indicators[to.slice(1)] === "number"
                ? `${Number(indicators[to.slice(1)]) > 99 ? "99+" : indicators[to.slice(1)]} unread` : "New update") : undefined}
            to={to}
            className={({ isActive }) =>
              `flex flex-col items-center justify-center gap-1 rounded-xl text-[11px] font-semibold ${
                isActive ? "bg-[var(--ac-surface-2)] text-[var(--ac-rose-ink)]" : "text-[var(--ac-muted)]"
              }`
            }
          >
            <span className="relative"><Icon className="h-5 w-5" />{badge(to)}</span>
            {label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
