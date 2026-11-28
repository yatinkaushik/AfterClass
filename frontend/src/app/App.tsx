import { Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ToastHost } from "@/components/ToastHost";
import { AppLayout } from "@/layouts/AppLayout";
import { ActivitiesPage } from "@/pages/ActivitiesPage";
import { AdminPage } from "@/pages/AdminPage";
import { ChatPage } from "@/pages/ChatPage";
import { DiscoverPage } from "@/pages/DiscoverPage";
import { LandingAuthPage } from "@/pages/LandingAuthPage";
import { LikesPage } from "@/pages/LikesPage";
import { ProfilePage } from "@/pages/ProfilePage";
import { SecretCrushPage } from "@/pages/SecretCrushPage";
import { useAuthStore } from "@/stores/authStore";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 15_000,
    },
  },
});

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const token = useAuthStore((s) => s.accessToken);
  if (!token) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export function App() {
  const token = useAuthStore((s) => s.accessToken);

  return (
    <QueryClientProvider client={queryClient}>
      <ToastHost />
      <Routes>
        <Route
          path="/"
          element={token ? <Navigate to="/discover" replace /> : <LandingAuthPage />}
        />
        <Route
          element={
            <ProtectedRoute>
              <AppLayout />
            </ProtectedRoute>
          }
        >
          <Route path="/discover" element={<DiscoverPage />} />
          <Route path="/likes" element={<LikesPage />} />
          <Route path="/secret-crush" element={<SecretCrushPage />} />
          <Route path="/activities" element={<ActivitiesPage />} />
          <Route path="/chat" element={<ChatPage />} />
          <Route path="/chat/:matchId" element={<ChatPage />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="/admin" element={<AdminPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </QueryClientProvider>
  );
}

export default App;
