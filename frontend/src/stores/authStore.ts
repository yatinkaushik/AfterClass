import { create } from "zustand";
import { persist } from "zustand/middleware";
import { clearMomentDrafts } from "@/lib/momentDrafts";

export interface ToastItem {
  id: string;
  title: string;
  body?: string;
  tone?: "default" | "success" | "rose" | "error";
}

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  sessionReady: boolean;
  theme: "dark" | "light";
  toasts: ToastItem[];
  setTokens: (access: string, refresh: string) => void;
  setTheme: (theme: "dark" | "light") => void;
  toggleTheme: () => void;
  logout: () => Promise<void>;
  restoreSession: () => Promise<void>;
  pushToast: (toast: Omit<ToastItem, "id">) => void;
  dismissToast: (id: string) => void;
}

const applyTheme = (theme: "dark" | "light") => {
  if (typeof document !== "undefined") {
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#100e17" : "#faf6f2");
  }
};

let sessionRestore: Promise<void> | undefined;

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      sessionReady: false,
      theme: "dark",
      toasts: [],
      setTokens: (accessToken, refreshToken) => {
        if (!get().accessToken) clearMomentDrafts();
        set({ accessToken, refreshToken, sessionReady: true });
      },
      restoreSession: () => {
        if (get().sessionReady) return Promise.resolve();
        sessionRestore ??= fetch("/api/v1/auth/session", { cache: "no-store" })
          .then(async (response) => response.ok ? (await response.json()).access_token as string | null : null)
          .catch(() => null)
          .then((accessToken) => {
            if (!accessToken) clearMomentDrafts();
            if (!get().sessionReady) set({ accessToken, sessionReady: true });
          })
          .finally(() => { sessionRestore = undefined; });
        return sessionRestore;
      },
      setTheme: (theme) => {
        applyTheme(theme);
        set({ theme });
      },
      toggleTheme: () => {
        const next = get().theme === "dark" ? "light" : "dark";
        applyTheme(next);
        set({ theme: next });
      },
      logout: async () => {
        const token = get().accessToken;
        clearMomentDrafts();
        set({ accessToken: null, refreshToken: null, sessionReady: !token });
        if (token) {
          await fetch("/api/v1/auth/logout", {
            method: "POST",
            headers: { Authorization: `Bearer ${token}` },
          }).catch(() => {});
          if (!get().accessToken) set({ sessionReady: true });
        }
      },
      pushToast: (toast) => {
        const id = Math.random().toString(36).slice(2, 10);
        set((s) => ({ toasts: [...s.toasts.slice(-3), { ...toast, id }] }));
        setTimeout(() => {
          set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }));
        }, 4500);
      },
      dismissToast: (id) =>
        set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
    }),
    {
      name: "afterclass-auth",
      version: 1,
      partialize: (state) => ({ theme: state.theme }),
      migrate: (state) => ({ theme: (state as { theme?: string } | undefined)?.theme === "light" ? "light" : "dark" }),
      merge: (persisted, current) => ({
        ...current, theme: (persisted as { theme?: string } | undefined)?.theme === "light" ? "light" : "dark",
      }),
      onRehydrateStorage: () => (state) => {
        if (state?.theme) applyTheme(state.theme);
      },
    }
  )
);
