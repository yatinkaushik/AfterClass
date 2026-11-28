import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  CalendarHeart,
  EyeOff,
  Flame,
  Heart,
  LogOut,
  MessageCircle,
  ShieldCheck,
  Sparkles,
  User as UserIcon,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useRealtimeSocket } from "@/hooks/useWebSocket";
import { useAuthStore } from "@/stores/authStore";
import type { NotificationItem, Profile } from "@/types/api";

export function AppLayout() {
  useRealtimeSocket();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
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
    { to: "/secret-crush", label: "Secret Crush", icon: Sparkles },
    { to: "/activities", label: "Hangouts", icon: CalendarHeart },
    { to: "/chat", label: "Chat", icon: MessageCircle },
    { to: "/profile", label: "Profile", icon: UserIcon },
  ];

  if (profile?.is_admin) {
    navItems.push({ to: "/admin", label: "Admin", icon: ShieldCheck });
  }

  return (
    <div className="min-h-screen bg-[#0b0d12] text-zinc-100">
      {/* Desktop Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-white/10 bg-zinc-950/80 px-4 py-6 backdrop-blur-xl md:flex">
        <div className="px-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-rose-500 to-purple-600 shadow-lg shadow-rose-500/20">
              <Heart className="h-5 w-5 fill-white text-white" />
            </div>
            <div>
              <span className="text-lg font-bold tracking-tight text-white">AfterClass</span>
              <p className="text-[10px] font-medium tracking-wide text-zinc-400">
                Something more than attendance.
              </p>
            </div>
          </div>
          {profile && (
            <div className="mt-4 flex flex-wrap items-center gap-1.5">
              <span className="inline-flex items-center rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
                {profile.campus.short_name} Verified
              </span>
              {profile.is_incognito && (
                <span className="inline-flex items-center gap-1 rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-0.5 text-[11px] font-medium text-violet-300">
                  <EyeOff className="h-3 w-3" /> Incognito
                </span>
              )}
            </div>
          )}
        </div>

        <nav className="mt-7 flex-1 space-y-1">
          {navItems.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-2xl px-3.5 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? "bg-gradient-to-r from-rose-500/20 to-purple-500/10 text-rose-300 ring-1 ring-rose-500/30"
                    : "text-zinc-400 hover:bg-white/5 hover:text-zinc-100"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-white/10 pt-4">
          <button
            onClick={() => {
              logout();
              navigate("/");
            }}
            className="flex w-full items-center gap-3 rounded-2xl px-3.5 py-2.5 text-sm font-medium text-zinc-400 transition hover:bg-white/5 hover:text-rose-300"
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-h-screen flex-col pb-20 md:pl-64 md:pb-0">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-white/10 bg-[#0b0d12]/80 px-4 py-3 backdrop-blur-xl md:px-8">
          <div className="flex items-center gap-2 md:hidden">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-rose-500 to-purple-600">
              <Heart className="h-4 w-4 fill-white text-white" />
            </div>
            <span className="font-bold text-white">AfterClass</span>
          </div>
          <div className="hidden text-xs text-zinc-400 md:block">
            {profile ? (
              <span>
                Signed in as <strong className="text-zinc-200">@{profile.handle}</strong> ·{" "}
                {profile.campus.name}
              </span>
            ) : (
              "Loading campus session..."
            )}
          </div>

          <div className="relative flex items-center gap-2">
            <button
              onClick={() => setShowNotifs((v) => !v)}
              className="relative rounded-xl border border-white/10 bg-zinc-900 p-2 text-zinc-300 transition hover:bg-zinc-800"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadNotifs > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">
                  {unreadNotifs}
                </span>
              )}
            </button>

            {showNotifs && (
              <div className="absolute right-0 top-12 z-40 w-80 rounded-2xl border border-white/10 bg-zinc-900 p-3 shadow-2xl">
                <div className="flex items-center justify-between px-1 pb-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                    Notifications
                  </span>
                  {unreadNotifs > 0 && (
                    <button
                      onClick={markAllRead}
                      className="text-xs font-medium text-rose-400 hover:text-rose-300"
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
                          n.is_read ? "bg-zinc-950/40 text-zinc-400" : "bg-rose-500/10 text-zinc-100"
                        } hover:bg-white/5`}
                      >
                        <p className="text-xs font-semibold">{n.title}</p>
                        <p className="mt-0.5 line-clamp-2 text-[11px] text-zinc-400">{n.body}</p>
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>
        </header>

        <main className="mx-auto w-full max-w-5xl flex-1 p-4 md:p-8">
          <Outlet />
        </main>
      </div>

      {/* Mobile Bottom Nav */}
      <nav className="fixed inset-x-0 bottom-0 z-30 flex items-center justify-around border-t border-white/10 bg-zinc-950/95 px-2 py-2 backdrop-blur-xl md:hidden">
        {navItems.slice(0, 6).map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex flex-col items-center gap-0.5 rounded-xl px-2.5 py-1 text-[10px] font-medium ${
                isActive ? "text-rose-400" : "text-zinc-500"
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
