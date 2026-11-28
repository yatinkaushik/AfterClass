import { useState } from "react";
import { NavLink, Outlet, useMatch, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  CalendarHeart,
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
import { BrandMark } from "@/components/BrandMark";
import { useRealtimeSocket } from "@/hooks/useWebSocket";
import { useAuthStore } from "@/stores/authStore";
import type { NotificationItem, Profile } from "@/types/api";

export function AppLayout() {
  const realtime = useRealtimeSocket();
  const inConversation = Boolean(useMatch("/chat/:matchId"));
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const theme = useAuthStore((s) => s.theme);
  const toggleTheme = useAuthStore((s) => s.toggleTheme);
  const ThemeIcon = theme === "dark" ? Sun : Moon;
  const logout = useAuthStore((s) => s.logout);
  const [showNotifs, setShowNotifs] = useState(false);

  const { data: profile } = useQuery({
    queryKey: ["me"],
    queryFn: () => apiFetch<Profile>("/api/v1/profile/me"),
  });

  const { data: notifications = [] } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiFetch<NotificationItem[]>("/api/v1/notifications"),
    refetchInterval: 30000,
  });

  const unreadNotifs = notifications.filter((n) => !n.is_read).length;

  const markAllRead = async () => {
    await apiFetch("/api/v1/notifications/read-all", { method: "POST" });
    queryClient.invalidateQueries({ queryKey: ["notifications"] });
  };

  const navItems = [
    { to: "/discover", label: "Discover", icon: Flame },
    { to: "/likes", label: "Likes", icon: Heart },
    { to: "/secret-crush", label: "Crush", icon: Sparkles },
    { to: "/chat", label: "Chats", icon: MessageCircle },
    { to: "/profile", label: "Profile", icon: UserIcon },
  ];

  return (
    <div className="min-h-screen bg-[var(--ac-bg)] text-[var(--ac-text)] [--ac-mobile-nav:calc(3.75rem+env(safe-area-inset-bottom))]">
      {/* Desktop Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-[var(--ac-border)] bg-[var(--ac-surface)] px-4 py-6 backdrop-blur-xl md:flex">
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

        <nav aria-label="Main navigation" className="mt-7 flex-1 space-y-1">
          {[...navItems, { to: "/activities", label: "Hangouts", icon: CalendarHeart }].map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-2xl px-3.5 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? "bg-[var(--ac-surface-2)] text-[var(--ac-rose-ink)] ring-1 ring-[var(--ac-border)]"
                    : "text-[var(--ac-muted)] hover:bg-[var(--ac-surface-2)] hover:text-[var(--ac-text)]"
                }`
              }
            >
              <Icon className="h-4 w-4" />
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
      <div className="flex min-h-screen flex-col pb-[var(--ac-mobile-nav)] md:pl-64 md:pb-0">
        <header className={`${inConversation ? "hidden md:flex" : "flex"} sticky top-0 z-20 items-center justify-between border-b border-[var(--ac-border)] bg-[var(--ac-bg)] px-4 py-2 md:px-8`}>
          <div className="flex items-center gap-2 md:hidden">
            <BrandMark className="h-8 w-8" />
            <span className="font-bold text-[var(--ac-text)]">AfterClass</span>
          </div>
          <div className="hidden text-xs text-[var(--ac-muted)] md:block">
            {profile ? (
              <span>
                Signed in as <strong className="text-[var(--ac-text)]">@{profile.handle}</strong> ·{" "}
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
              className="ac-control grid size-9 place-items-center rounded-xl"
            >
              <ThemeIcon className="size-4" />
            </button>
            {profile?.is_admin && (
              <NavLink to="/admin" aria-label="Admin" className="rounded-xl p-2 md:hidden">
                <ShieldCheck className="h-5 w-5" />
              </NavLink>
            )}
            <button
              onClick={() => setShowNotifs((v) => !v)}
              className="ac-control relative grid size-9 place-items-center rounded-xl"
              aria-label="Notifications"
              aria-expanded={showNotifs}
            >
              <Bell className="h-4 w-4" />
              {unreadNotifs > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">
                  {unreadNotifs}
                </span>
              )}
            </button>

            {showNotifs && (
              <div className="absolute right-0 top-12 z-40 w-80 max-w-[calc(100vw-2rem)] ac-panel rounded-2xl p-3 shadow-2xl">
                <div className="flex items-center justify-between px-1 pb-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-[var(--ac-muted)]">
                    Notifications
                  </span>
                  {unreadNotifs > 0 && (
                    <button
                      onClick={markAllRead}
                      className="text-xs font-medium text-[var(--ac-rose-ink)] hover:text-[var(--ac-rose-ink)]"
                    >
                      Mark all read
                    </button>
                  )}
                </div>
                <div className="max-h-72 space-y-1.5 overflow-y-auto">
                  {notifications.length === 0 ? (
                    <p className="py-6 text-center text-xs text-zinc-500">No notifications yet.</p>
                  ) : (
                    notifications.map((n) => (
                      <button
                        key={n.id}
                        onClick={() => {
                          setShowNotifs(false);
                          if (n.link) navigate(n.link);
                        }}
                        className={`w-full rounded-xl p-2.5 text-left transition ${
                          n.is_read ? "bg-[var(--ac-surface-2)] text-[var(--ac-muted)]" : "bg-rose-500/10 text-[var(--ac-text)]"
                        } hover:bg-white/5`}
                      >
                        <p className="text-xs font-semibold">{n.title}</p>
                        <p className="mt-0.5 line-clamp-2 text-[11px] text-[var(--ac-muted)]">{n.body}</p>
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>
        </header>

        <main className="mx-auto w-full max-w-5xl flex-1 p-4 md:p-8">
          <Outlet context={realtime} />
        </main>
      </div>

      {/* Mobile Bottom Nav */}
      <nav aria-label="Main navigation" className={`${inConversation ? "!hidden" : ""} fixed inset-x-0 bottom-0 z-30 grid h-[var(--ac-mobile-nav)] grid-cols-5 border-t border-[var(--ac-border)] bg-[var(--ac-surface)] px-2 pb-[env(safe-area-inset-bottom)] md:hidden`}>
        {navItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex flex-col items-center justify-center gap-1 rounded-xl text-[11px] font-semibold ${
                isActive ? "bg-[var(--ac-surface-2)] text-[var(--ac-rose-ink)]" : "text-[var(--ac-muted)]"
              }`
            }
          >
            <Icon className="h-5 w-5" />
            {label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
