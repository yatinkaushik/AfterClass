import { Heart, Sparkles, X } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";

export function ToastHost() {
  const toasts = useAuthStore((s) => s.toasts);
  const dismissToast = useAuthStore((s) => s.dismissToast);

  return (
    <div className="pointer-events-none fixed inset-x-4 top-4 z-50 flex max-w-sm flex-col gap-2 sm:left-auto sm:w-full">
        {toasts.map((t) => (
          <div
            key={t.id}
            className="ac-toast pointer-events-auto flex items-start gap-3 rounded-2xl border border-[var(--ac-border)] bg-[var(--ac-surface)] p-3 shadow-2xl"
          >
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-rose-500/20 text-rose-400">
              {t.tone === "rose" ? <Heart className="h-4 w-4" aria-hidden /> : <Sparkles className="h-4 w-4" aria-hidden />}
            </div>
            <div className="min-w-0 flex-1 [overflow-wrap:anywhere]" role={t.tone === "error" ? "alert" : "status"}>
              <p className="text-sm font-semibold text-[var(--ac-text)]">{t.title}</p>
              {t.body && <p className="mt-0.5 text-xs text-[var(--ac-muted)]">{t.body}</p>}
            </div>
            <button
              onClick={() => dismissToast(t.id)}
              className="grid size-11 shrink-0 place-items-center rounded-lg text-[var(--ac-muted)] hover:bg-[var(--ac-surface-2)]"
              aria-label="Dismiss notification"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        ))}
    </div>
  );
}
