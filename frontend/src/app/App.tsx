import { useEffect, useMemo } from "react";
import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { ToastHost } from "@/components/ToastHost";
import { AppLayout } from "@/layouts/AppLayout";
import { DailyQuestionPage, DateIdeasPage } from "@/pages/EngagementPages";
import { NotificationsPage } from "@/pages/NotificationsPage";
import { ActivitiesPage } from "@/pages/ActivitiesPage";
import { AdminPage } from "@/pages/AdminPage";
import { BlindMatchPage } from "@/pages/BlindMatchPage";
import { ChatPage } from "@/pages/ChatPage";
import { DiscoverPage } from "@/pages/DiscoverPage";
import { LandingAuthPage } from "@/pages/LandingAuthPage";
import { LikesPage } from "@/pages/LikesPage";
import { OnboardingPage } from "@/pages/OnboardingPage";
import { ProfilePage } from "@/pages/ProfilePage";
import { WeeklyPickPage } from "@/pages/WeeklyPickPage";
import { SecretCrushPage } from "@/pages/SecretCrushPage";
import { useAuthStore } from "@/stores/authStore";
import { apiFetch } from "@/lib/api";
import type { Profile } from "@/types/api";

function AccountRoute({ onboarding = false }: { onboarding?: boolean }) {
  const token = useAuthStore((state) => state.accessToken);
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
  if (onboarding) return completed ? <Navigate to="/discover" replace /> : <OnboardingPage />;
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
          element={token ? <Navigate to="/discover" replace /> : <LandingAuthPage />}
        />
        <Route path="/onboarding" element={<AccountRoute onboarding />} />
        <Route element={<AccountRoute />}>
          <Route element={<AppLayout />}>
            <Route path="/discover" element={<DiscoverPage />} />
            <Route path="/daily-question" element={<DailyQuestionPage />} />
            <Route path="/date-ideas" element={<DateIdeasPage />} />
            <Route path="/notifications" element={<NotificationsPage />} />
            <Route path="/weekly-pick" element={<WeeklyPickPage />} />
            <Route path="/blind-match" element={<BlindMatchPage />} />
            <Route path="/likes" element={<LikesPage />} />
            <Route path="/secret-crush" element={<SecretCrushPage />} />
            <Route path="/activities" element={<ActivitiesPage />} />
            <Route path="/chat" element={<ChatPage />} />
            <Route path="/chat/:matchId" element={<ChatPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/admin" element={<AdminPage />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </QueryClientProvider>
  );
}

export default App;
