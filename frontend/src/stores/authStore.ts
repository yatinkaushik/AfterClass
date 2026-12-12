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
  sessionError: string | null;
  theme: "dark" | "light";
  toasts: ToastItem[];
  setTokens: (access: string, refresh: string) => void;
  setTheme: (theme: "dark" | "light") => void;
  toggleTheme: () => void;
  logout: () => Promise<void>;
  restoreSession: () => Promise<void>;
  recoverSession: () => Promise<"restored" | "anonymous" | "unavailable">;
  pushToast: (toast: Omit<ToastItem, "id">) => void;
  dismissToast: (id: string) => void;
}

const applyTheme = (theme: "dark" | "light") => {
  if (typeof document !== "undefined") {
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#100e17" : "#faf6f2");
  }
};

type BrowserSession = { status: "restored"; accessToken: string; refreshToken: string }
  | { status: "anonymous" }
  | { status: "unavailable" };
let sessionRestore: Promise<BrowserSession> | undefined;

async function requestBrowserSession(): Promise<BrowserSession> {
  try {
    const response = await fetch("/api/v1/auth/session", { cache: "no-store", credentials: "same-origin" });
    if (!response.ok) return { status: "unavailable" };
    const body = await response.json();
    if (body?.access_token === null) return { status: "anonymous" };
    if (typeof body?.access_token !== "string" || typeof body?.refresh_token !== "string") return { status: "unavailable" };
    return { status: "restored", accessToken: body.access_token, refreshToken: body.refresh_token };
  } catch {
    return { status: "unavailable" };
  }
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      sessionReady: false,
      sessionError: null,
      theme: "dark",
      toasts: [],
      setTokens: (accessToken, refreshToken) => {
        if (!get().accessToken) clearMomentDrafts();
        set({ accessToken, refreshToken, sessionReady: true, sessionError: null });
      },
      restoreSession: () => {
        if (get().sessionReady) return Promise.resolve();
        sessionRestore ??= requestBrowserSession();
        const pending = sessionRestore;
        return pending.then((result) => {
          if (get().sessionReady) return;
          if (result.status === "restored") {
            set({ accessToken: result.accessToken, refreshToken: result.refreshToken, sessionReady: true, sessionError: null });
          } else if (result.status === "anonymous") {
            clearMomentDrafts();
            set({ accessToken: null, refreshToken: null, sessionReady: true, sessionError: null });
          } else {
            set({ sessionError: "Connection interrupted. AfterClass is trying to restore your session. Check your network and retry." });
          }
        }).finally(() => { if (sessionRestore === pending) sessionRestore = undefined; });
      },
      recoverSession: async () => {
        sessionRestore ??= requestBrowserSession();
        const pending = sessionRestore;
        const result = await pending.finally(() => { if (sessionRestore === pending) sessionRestore = undefined; });
        if (result.status === "unavailable") {
          set({ sessionError: "Connection interrupted. Your session is being kept while AfterClass reconnects." });
          return "unavailable";
        }
        if (result.status === "anonymous") {
          await get().logout();
          set({ sessionReady: true, sessionError: null });
          return "anonymous";
        }
        get().setTokens(result.accessToken, result.refreshToken);
        return "restored";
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
        set({ accessToken: null, refreshToken: null, sessionReady: true, sessionError: null });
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
