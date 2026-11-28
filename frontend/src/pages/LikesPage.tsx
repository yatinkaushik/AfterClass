import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Heart, Sparkles, X } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { DiscoveryCard } from "@/types/api";

export function LikesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const pushToast = useAuthStore((s) => s.pushToast);

  const { data: likes = [], isLoading } = useQuery({
    queryKey: ["likes-received"],
    queryFn: () => apiFetch<DiscoveryCard[]>("/api/v1/discovery/likes-received"),
  });

  const respond = async (card: DiscoveryCard, action: "like" | "pass") => {
    try {
      const res = await apiFetch<{ matched: boolean; match_id: number | null }>(
        "/api/v1/discovery/swipe",
        {
          method: "POST",
          body: JSON.stringify({ target_user_id: card.user_id, action }),
        }
      );
      queryClient.invalidateQueries({ queryKey: ["likes-received"] });
      queryClient.invalidateQueries({ queryKey: ["discovery"] });
      if (res.matched && res.match_id) {
        queryClient.invalidateQueries({ queryKey: ["matches"] });
        pushToast({
          title: `Matched with ${card.display_name}!`,
          body: "Opening your chat thread...",
          tone: "rose",
        });
        navigate(`/chat/${res.match_id}`);
      }
    } catch (err: any) {
      pushToast({ title: "Error", body: err.message, tone: "error" });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[var(--ac-text)]">People Who Liked You</h1>
        <p className="text-xs text-[var(--ac-muted)]">
          Always 100% free to view and match — zero blurred cards or paywalls.
        </p>
      </div>

      {isLoading ? (
        <p className="text-sm text-[var(--ac-muted)]">Loading likes...</p>
      ) : likes.length === 0 ? (
        <div className="rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] p-10 text-center">
          <Sparkles className="mx-auto h-9 w-9 text-[var(--ac-rose-ink)]" />
          <h3 className="mt-3 text-base font-semibold text-[var(--ac-text)]">No pending likes right now</h3>
          <p className="mt-1 text-xs text-[var(--ac-muted)]">
            Update your prompts or join a Campus Hangout to meet more students.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {likes.map((card) => (
            <div
              key={card.user_id}
              className="overflow-hidden rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] shadow-lg"
            >
              <div className="relative aspect-[4/3.5] bg-[var(--ac-surface-2)]">
                {card.photos[0] && (
                  <img
                    src={card.photos[0].url}
                    alt={card.display_name}
                    className="h-full w-full object-cover"
                  />
                )}
                <span className="absolute right-3 top-3 rounded-full bg-rose-600/90 px-2.5 py-0.5 text-xs font-bold text-white">
                  {card.compatibility_score}% Match
                </span>
              </div>
              <div className="space-y-3 p-4">
                <div>
                  <h3 className="text-base font-bold text-[var(--ac-text)]">
                    {card.display_name}, {card.age}
                  </h3>
                  <p className="text-xs text-[var(--ac-muted)]">
                    {card.degree_level} · {card.department}
                  </p>
                </div>
                {card.liked_item_type === "photo" && (
                  <p className="text-xs font-medium text-[var(--ac-rose-ink)]">Liked one of your photos</p>
                )}
                {card.liked_item_type === "prompt" && (
                  <p className="break-words text-xs font-medium text-[var(--ac-rose-ink)]">
                    {card.liked_item_ref ? `Liked your prompt ?${card.liked_item_ref}?` : "Liked one of your prompts"}
                  </p>
                )}
                {card.liked_you_note && (
                  <p className="rounded-xl border border-rose-500/20 bg-rose-500/10 p-2.5 text-xs text-[var(--ac-rose-ink)]">
                    "{card.liked_you_note}"
                  </p>
                )}
                <div className="flex gap-2">
                  <button
                    onClick={() => respond(card, "pass")}
                    className="flex flex-1 items-center justify-center gap-1 rounded-xl border border-[var(--ac-border)] py-2 text-xs font-medium text-[var(--ac-text)] hover:bg-white/5"
                  >
                    <X className="h-4 w-4" /> Pass
                  </button>
                  <button
                    onClick={() => respond(card, "like")}
                    className="flex flex-1 items-center justify-center gap-1 rounded-xl bg-rose-600 py-2 text-xs font-semibold text-white hover:bg-rose-500"
                  >
                    <Heart className="h-4 w-4 fill-white" /> Match
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
