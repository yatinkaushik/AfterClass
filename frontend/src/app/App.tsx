import { Component, lazy, Suspense, useEffect, useMemo, type ComponentType, type ReactNode } from "react";
import { Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { ToastHost } from "@/components/ToastHost";
import { LandingAuthPage } from "@/pages/LandingAuthPage";
import { useAuthStore } from "@/stores/authStore";
import { apiFetch } from "@/lib/api";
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

function AccountRoute({ onboarding = false }: { onboarding?: boolean }) {
  const { pathname } = useLocation();
  const token = useAuthStore((state) => state.accessToken);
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
  const queryClient = useMemo(() => new QueryClient({
    defaultOptions: { queries: { retry: 1, staleTime: 15_000 } },
  }), [token]);

  useEffect(() => { void restoreSession(); }, [restoreSession]);

  if (!ready) return <p className="p-6" role="status">Opening AfterClass...</p>;
  return (
    <QueryClientProvider client={queryClient}>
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
            <Route path="/double-dates" element={<RouteView><DoubleDatesPage /></RouteView>} />
            <Route path="/moments" element={<RouteView><MomentsPage /></RouteView>} />
            <Route path="/music" element={<RouteView><MusicPage /></RouteView>} />
            <Route path="/date-experiences" element={<RouteView><DateExperiencesPage /></RouteView>} />
            <Route path="/daily-question" element={<RouteView><DailyQuestionPage /></RouteView>} />
            <Route path="/date-ideas" element={<RouteView><DateIdeasPage /></RouteView>} />
            <Route path="/notifications" element={<RouteView><NotificationsPage /></RouteView>} />
            <Route path="/weekly-pick" element={<RouteView><WeeklyPickPage /></RouteView>} />
            <Route path="/blind-match" element={<RouteView><BlindMatchPage /></RouteView>} />
            <Route path="/likes" element={<RouteView><LikesPage /></RouteView>} />
            <Route path="/secret-crush" element={<RouteView><SecretCrushPage /></RouteView>} />
            <Route path="/campus" element={<RouteView><CampusHubPage /></RouteView>} />
            <Route path="/activities" element={<RouteView><ActivitiesPage /></RouteView>} />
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
