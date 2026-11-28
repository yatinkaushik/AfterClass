import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, MessageCircle, Sparkles, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { SecretCrushItem } from "@/types/api";

export function SecretCrushPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const pushToast = useAuthStore((s) => s.pushToast);
  const [handleInput, setHandleInput] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const { data: crushes = [], isLoading } = useQuery({
    queryKey: ["secret-crushes"],
    queryFn: () => apiFetch<SecretCrushItem[]>("/api/v1/secret-crush"),
  });

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!handleInput.trim()) return;
    setSubmitting(true);
    try {
      const res = await apiFetch<SecretCrushItem>("/api/v1/secret-crush", {
        method: "POST",
        body: JSON.stringify({ target_handle: handleInput }),
      });
      setHandleInput("");
      queryClient.invalidateQueries({ queryKey: ["secret-crushes"] });
      queryClient.invalidateQueries({ queryKey: ["matches"] });
      if (res.is_revealed) {
        pushToast({
          title: "Mutual Secret Crush Reveal!",
          body: `You and @${res.target_handle} both added each other!`,
          tone: "rose",
        });
      } else {
        pushToast({
          title: "Secret Crush saved privately",
          body: `@${res.target_handle} will never know unless they add you too.`,
          tone: "success",
        });
      }
    } catch (err: any) {
      pushToast({ title: "Could not add crush", body: err.message, tone: "error" });
    } finally {
      setSubmitting(false);
    }
  };

  const handleRemove = async (id: number) => {
    await apiFetch(`/api/v1/secret-crush/${id}`, { method: "DELETE" });
    queryClient.invalidateQueries({ queryKey: ["secret-crushes"] });
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div className="rounded-3xl border border-purple-500/25 bg-gradient-to-br from-purple-500/15 via-zinc-900 to-rose-500/10 p-6">
        <div className="flex items-center gap-2 text-purple-300">
          <Sparkles className="h-5 w-5" />
          <span className="text-xs font-semibold uppercase tracking-wider">
            Zero-Awkwardness Campus Feature
          </span>
        </div>
        <h1 className="mt-2 text-2xl font-bold text-white">Secret Crush</h1>
        <p className="mt-1 text-sm text-zinc-300">
          Add up to 5 campus <code className="text-rose-300">@handles</code>. Your list is
          completely private — nobody is ever notified unless they add your handle too.
        </p>

        <form onSubmit={handleAdd} className="mt-5 flex flex-col gap-2 sm:flex-row">
          <input
            value={handleInput}
            onChange={(e) => setHandleInput(e.target.value)}
            placeholder="Enter campus handle (e.g. ananya.ece)"
            className="flex-1 rounded-xl border border-white/10 bg-zinc-950 px-4 py-2.5 text-sm text-white placeholder:text-zinc-500 outline-none focus:border-purple-400"
          />
          <button
            type="submit"
            disabled={submitting || crushes.length >= 5}
            className="rounded-xl bg-gradient-to-r from-purple-600 to-rose-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:opacity-95 disabled:opacity-50"
          >
            Add Secret Crush ({crushes.length}/5)
          </button>
        </form>
        <p className="mt-2 text-[11px] text-zinc-400">
          Demo tip: Signed in as Aarav? Try adding <code>ananya.ece</code> to see a live Mutual Reveal.
        </p>
      </div>

      <div className="space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-400">
          Your Secret Crushes
        </h2>
        {isLoading ? (
          <p className="text-sm text-zinc-400">Loading...</p>
        ) : crushes.length === 0 ? (
          <div className="rounded-2xl border border-white/10 bg-zinc-900/50 p-6 text-center text-sm text-zinc-400">
            No Secret Crushes added yet.
          </div>
        ) : (
          crushes.map((c) => (
            <div
              key={c.id}
              className={`flex items-center justify-between rounded-2xl border p-4 ${
                c.is_revealed
                  ? "border-rose-500/40 bg-rose-500/10"
                  : "border-white/10 bg-zinc-900/70"
              }`}
            >
              <div className="flex items-center gap-3">
                <div
                  className={`flex h-10 w-10 items-center justify-center rounded-xl ${
                    c.is_revealed
                      ? "bg-rose-500/20 text-rose-300"
                      : "bg-zinc-800 text-zinc-400"
                  }`}
                >
                  {c.is_revealed ? <Sparkles className="h-5 w-5" /> : <Lock className="h-4 w-4" />}
                </div>
                <div>
                  <p className="text-sm font-semibold text-white">@{c.target_handle}</p>
                  {c.is_revealed && c.matched_user ? (
                    <p className="text-xs text-rose-300">
                      Mutual Reveal! {c.matched_user.display_name} likes you too.
                    </p>
                  ) : (
                    <p className="text-xs text-zinc-400">Hidden · Waiting for mutual match</p>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-2">
                {c.is_revealed && (
                  <button
                    onClick={() => navigate("/chat")}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
                  >
                    <MessageCircle className="h-3.5 w-3.5" /> Chat
                  </button>
                )}
                <button
                  onClick={() => handleRemove(c.id)}
                  className="rounded-xl p-2 text-zinc-500 hover:bg-white/5 hover:text-red-400"
                  aria-label="Remove crush"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
