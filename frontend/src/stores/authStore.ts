import { create } from "zustand";
import { persist } from "zustand/middleware";

export interface ToastItem {
  id: string;
  title: string;
  body?: string;
  tone?: "default" | "success" | "rose" | "error";
}

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  theme: "dark" | "light";
  toasts: ToastItem[];
  setTokens: (access: string, refresh: string) => void;
  setTheme: (theme: "dark" | "light") => void;
  toggleTheme: () => void;
  logout: () => void;
  pushToast: (toast: Omit<ToastItem, "id">) => void;
  dismissToast: (id: string) => void;
}

const applyTheme = (theme: "dark" | "light") => {
  if (typeof document !== "undefined") {
    document.documentElement.dataset.theme = theme;
  }
};

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      theme: "dark",
      toasts: [],
      setTokens: (accessToken, refreshToken) => set({ accessToken, refreshToken }),
      setTheme: (theme) => {
        applyTheme(theme);
        set({ theme });
      },
      toggleTheme: () => {
        const next = get().theme === "dark" ? "light" : "dark";
        applyTheme(next);
        set({ theme: next });
      },
      logout: () => {
        const token = get().accessToken;
        if (token && typeof fetch !== "undefined") {
          fetch("/api/v1/auth/logout", {
            method: "POST",
            headers: { Authorization: `Bearer ${token}` },
          }).catch(() => {});
        }
        set({ accessToken: null, refreshToken: null });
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
      partialize: (state) => ({
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        theme: state.theme,
      }),
      onRehydrateStorage: () => (state) => {
        if (state?.theme) applyTheme(state.theme);
      },
    }
  )
);
