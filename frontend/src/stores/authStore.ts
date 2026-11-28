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
  toasts: ToastItem[];
  setTokens: (access: string, refresh: string) => void;
  logout: () => void;
  pushToast: (toast: Omit<ToastItem, "id">) => void;
  dismissToast: (id: string) => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      toasts: [],
      setTokens: (accessToken, refreshToken) => set({ accessToken, refreshToken }),
      logout: () => set({ accessToken: null, refreshToken: null }),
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
      }),
    }
  )
);
