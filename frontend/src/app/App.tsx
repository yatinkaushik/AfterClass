import { Component, lazy, Suspense, useEffect, useMemo, type ComponentType, type ReactNode } from "react";
import { Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { ToastHost } from "@/components/ToastHost";
import { LandingAuthPage } from "@/pages/LandingAuthPage";
import { useAuthStore } from "@/stores/authStore";
import { apiFetch } from "@/lib/api";
import { campusFeatures, useFeatureConfiguration } from "@/lib/features";
import type { Profile } from "@/types/api";

function warmRoute(importRoute: () => Promise<{ default: ComponentType }>) {
  let resolved: ComponentType | undefined;
  let loading: ReturnType<typeof importRoute> | undefined;
  function preload() {
    return loading ??= importRoute().then((module) => {
      resolved = module.default;
      return module;
    });
  }
  const Pending = lazy(preload);
  function View() {
    const Page = resolved ?? Pending;
    return <Page />;
  }
  return { View, preload, ready: () => Boolean(resolved) };
}

const layoutRoute = warmRoute(() => import("@/layouts/AppLayout").then((module) => ({ default: module.AppLayout })));
const AppLayout = layoutRoute.View;
const DailyQuestionPage = lazy(() => import("@/pages/EngagementPages").then((module) => ({ default: module.DailyQuestionPage })));
const DateIdeasPage = lazy(() => import("@/pages/EngagementPages").then((module) => ({ default: module.DateIdeasPage })));
const NotificationsPage = lazy(() => import("@/pages/NotificationsPage").then((module) => ({ default: module.NotificationsPage })));
const CampusHubPage = lazy(() => import('@/pages/CampusHubPage').then(module => ({ default: module.CampusHubPage })));
const ActivitiesPage = lazy(() => import("@/pages/ActivitiesPage").then((module) => ({ default: module.ActivitiesPage })));
const AdminPage = lazy(() => import("@/pages/AdminPage").then((module) => ({ default: module.AdminPage })));
const BlindMatchPage = lazy(() => import("@/pages/BlindMatchPage").then((module) => ({ default: module.BlindMatchPage })));
const ChatPage = lazy(() => import("@/pages/ChatPage").then((module) => ({ default: module.ChatPage })));
const discoveryRoute = warmRoute(() => import("@/pages/DiscoverPage").then((module) => ({ default: module.DiscoverPage })));
const DiscoverPage = discoveryRoute.View;
const DoubleDatesPage = lazy(() => import("@/pages/DoubleDatesPage").then((module) => ({ default: module.DoubleDatesPage })));
const MomentsPage = lazy(() => import("@/pages/MomentsPage").then((module) => ({ default: module.MomentsPage })));
const MusicPage = lazy(() => import("@/pages/MusicPage").then((module) => ({ default: module.MusicPage })));
const DateExperiencesPage = lazy(() => import("@/pages/DateExperiencesPage").then((module) => ({ default: module.DateExperiencesPage })));
const LikesPage = lazy(() => import("@/pages/LikesPage").then((module) => ({ default: module.LikesPage })));
const OnboardingPage = lazy(() => import("@/pages/OnboardingPage").then((module) => ({ default: module.OnboardingPage })));
const ProfilePage = lazy(() => import("@/pages/ProfilePage").then((module) => ({ default: module.ProfilePage })));
const WeeklyPickPage = lazy(() => import("@/pages/WeeklyPickPage").then((module) => ({ default: module.WeeklyPickPage })));
const SecretCrushPage = lazy(() => import("@/pages/SecretCrushPage").then((module) => ({ default: module.SecretCrushPage })));

class RouteError extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (this.state.failed) return <section className="p-6">
      <p role="alert">This page could not open. Reload to try again.</p>
      <button className="ac-control min-h-11 rounded-xl px-4" onClick={() => window.location.reload()}>Reload page</button>
    </section>;
    return this.props.children;
  }
}

function RouteView({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  return <RouteError key={pathname}>
    <Suspense fallback={<p className="p-6" role="status">Opening page…</p>}>{children}</Suspense>
  </RouteError>;
}

function OptionalRoute({ features, children }: { features: string[]; children: ReactNode }) {
  const configuration = useFeatureConfiguration();
  if (configuration.isPending) return <p className="p-6" role="status">Opening page…</p>;
  if (!features.some((feature) => configuration.data?.[feature])) return <Navigate to="/discover" replace />;
  return <RouteView>{children}</RouteView>;
}

function AccountRoute({ onboarding = false }: { onboarding?: boolean }) {
  const { pathname } = useLocation();
  const token = useAuthStore((state) => state.accessToken);
  useFeatureConfiguration();
  const prepareDiscovery = Boolean(token) && pathname === "/discover" && (!layoutRoute.ready() || !discoveryRoute.ready());
  const code = useQuery({
    queryKey: ["discovery-route-code"],
    enabled: prepareDiscovery,
    retry: false,
    staleTime: Infinity,
    queryFn: async () => {
      await Promise.all([layoutRoute.preload(), discoveryRoute.preload()]);
      return true;
    },
  });
  const profile = useQuery({
    queryKey: ["me"],
    queryFn: () => apiFetch<Profile>("/api/v1/profile/me"),
    enabled: Boolean(token),
  });

  if (!token) return <Navigate to="/" replace />;
  if (profile.isPending) return <p className="p-6" role="status">Loading your account...</p>;
  if (profile.isError) return (
    <div className="space-y-3 p-6">
      <p role="alert">We couldn't load your profile.</p>
      <button className="ac-control rounded-xl px-4 py-2" onClick={() => void profile.refetch()}>Retry</button>
      <button className="ac-control ml-2 rounded-xl px-4 py-2" onClick={() => void useAuthStore.getState().logout()}>Sign out</button>
    </div>
  );
  const completed = profile.data.onboarding_completed;
  if (onboarding) return completed ? <Navigate to="/discover" replace /> : <RouteView><OnboardingPage /></RouteView>;
  if (completed && prepareDiscovery && code.isPending) return <p className="p-6" role="status">Opening Discovery…</p>;
  return completed ? <Outlet /> : <Navigate to="/onboarding" replace />;
}

export function App() {
  const token = useAuthStore((state) => state.accessToken);
  const ready = useAuthStore((state) => state.sessionReady);
  const restoreSession = useAuthStore((state) => state.restoreSession);
  const sessionError = useAuthStore((state) => state.sessionError);
  const recoverSession = useAuthStore((state) => state.recoverSession);
  const queryClient = useMemo(() => new QueryClient({
    defaultOptions: { queries: { retry: 1, staleTime: 15_000 } },
  }), [token]);

  useEffect(() => { void restoreSession(); }, [restoreSession]);
  useEffect(() => {
    const recover = () => {
      if (sessionError && document.visibilityState === "visible" && navigator.onLine) void recoverSession();
    };
    window.addEventListener("online", recover);
    document.addEventListener("visibilitychange", recover);
    return () => {
      window.removeEventListener("online", recover);
      document.removeEventListener("visibilitychange", recover);
    };
  }, [recoverSession, sessionError]);

  if (!ready) return sessionError
    ? <main className="m-auto grid max-w-lg gap-4 p-6" role="alert">
      <p>{sessionError}</p><button className="ac-control min-h-11 rounded-xl px-4" onClick={() => void restoreSession()}>Retry connection</button>
    </main>
    : <p className="p-6" role="status">Opening AfterClass...</p>;
  return (
    <QueryClientProvider client={queryClient}>
      {sessionError && <div className="fixed inset-x-3 top-3 z-[100] mx-auto flex max-w-xl items-center justify-between gap-3 rounded-2xl border border-[var(--ac-border)] bg-[var(--ac-surface)] p-3 shadow-lg" role="status">
        <span>{sessionError}</span><button className="ac-control min-h-11 shrink-0 rounded-xl px-4" onClick={() => void recoverSession()}>Retry</button>
      </div>}
      <ToastHost />
      <Routes>
        <Route
          path="/"
          element={token ? <Navigate to="/discover" replace /> : <RouteError><LandingAuthPage /></RouteError>}
        />
        <Route path="/onboarding" element={<AccountRoute onboarding />} />
        <Route element={<AccountRoute />}>
          <Route element={<RouteError><Suspense fallback={<p className="p-6" role="status">Opening campus…</p>}>
            <AppLayout />
          </Suspense></RouteError>}>
            <Route path="/discover" element={<RouteView><DiscoverPage /></RouteView>} />
            <Route path="/double-dates" element={<OptionalRoute features={["double_dates"]}><DoubleDatesPage /></OptionalRoute>} />
            <Route path="/moments" element={<OptionalRoute features={["campus_moments"]}><MomentsPage /></OptionalRoute>} />
            <Route path="/music" element={<OptionalRoute features={["music_chemistry"]}><MusicPage /></OptionalRoute>} />
            <Route path="/date-experiences" element={<OptionalRoute features={["date_planning"]}><DateExperiencesPage /></OptionalRoute>} />
            <Route path="/daily-question" element={<OptionalRoute features={["daily_question"]}><DailyQuestionPage /></OptionalRoute>} />
            <Route path="/date-ideas" element={<OptionalRoute features={["campus_date_ideas"]}><DateIdeasPage /></OptionalRoute>} />
            <Route path="/notifications" element={<RouteView><NotificationsPage /></RouteView>} />
            <Route path="/weekly-pick" element={<OptionalRoute features={["weekly_pick"]}><WeeklyPickPage /></OptionalRoute>} />
            <Route path="/blind-match" element={<OptionalRoute features={["blind_match"]}><BlindMatchPage /></OptionalRoute>} />
            <Route path="/likes" element={<RouteView><LikesPage /></RouteView>} />
            <Route path="/secret-crush" element={<RouteView><SecretCrushPage /></RouteView>} />
            <Route path="/campus" element={<OptionalRoute features={[...campusFeatures]}><CampusHubPage /></OptionalRoute>} />
            <Route path="/activities" element={<OptionalRoute features={["hangouts"]}><ActivitiesPage /></OptionalRoute>} />
            <Route path="/chat" element={<RouteView><ChatPage /></RouteView>} />
            <Route path="/chat/:matchId" element={<RouteView><ChatPage /></RouteView>} />
            <Route path="/profile" element={<RouteView><ProfilePage /></RouteView>} />
            <Route path="/admin" element={<RouteView><AdminPage /></RouteView>} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </QueryClientProvider>
  );
}

export default App;
