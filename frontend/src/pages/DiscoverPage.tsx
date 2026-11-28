import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  GraduationCap,
  Heart,
  MessageSquarePlus,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { SafetyModal } from "@/components/SafetyModal";
import { useAuthStore } from "@/stores/authStore";
import type { DiscoveryCard } from "@/types/api";

export function DiscoverPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const pushToast = useAuthStore((s) => s.pushToast);

  const [intentFilter, setIntentFilter] = useState<string>("");
  const [deptFilter, setDeptFilter] = useState<string>("");
  const [noteModalCard, setNoteModalCard] = useState<DiscoveryCard | null>(null);
  const [noteText, setNoteText] = useState("");
  const [safetyTarget, setSafetyTarget] = useState<{ id: number; name: string } | null>(null);
  const [matchedBanner, setMatchedBanner] = useState<{
    name: string;
    matchId: number;
    score: number;
  } | null>(null);

  const { data: cards = [], isLoading } = useQuery({
    queryKey: ["discovery", intentFilter, deptFilter],
    queryFn: () => {
      const params = new URLSearchParams();
      if (intentFilter) params.set("intent", intentFilter);
      if (deptFilter.trim()) params.set("department", deptFilter.trim());
      return apiFetch<DiscoveryCard[]>(`/api/v1/discovery/feed?${params.toString()}`);
    },
  });

  const currentCard = cards[0];

  const handleSwipe = async (
    card: DiscoveryCard,
    action: "like" | "pass" | "super_note",
    note?: string
  ) => {
    try {
      const res = await apiFetch<{
        matched: boolean;
        match_id: number | null;
        compatibility_score: number | null;
      }>("/api/v1/discovery/swipe", {
        method: "POST",
        body: JSON.stringify({
          target_user_id: card.user_id,
          action,
          note: note || null,
        }),
      });
      queryClient.setQueryData<DiscoveryCard[]>(
        ["discovery", intentFilter, deptFilter],
        (prev = []) => prev.filter((c) => c.user_id !== card.user_id)
      );
      if (res.matched && res.match_id) {
        setMatchedBanner({
          name: card.display_name,
          matchId: res.match_id,
          score: res.compatibility_score || card.compatibility_score,
        });
        queryClient.invalidateQueries({ queryKey: ["matches"] });
      }
    } catch (err: any) {
      pushToast({ title: "Action failed", body: err.message, tone: "error" });
    }
  };

  const handleUndo = async () => {
    try {
      const card = await apiFetch<DiscoveryCard | null>("/api/v1/discovery/undo", {
        method: "POST",
      });
      if (card) {
        queryClient.setQueryData<DiscoveryCard[]>(
          ["discovery", intentFilter, deptFilter],
          (prev = []) => [card, ...prev.filter((c) => c.user_id !== card.user_id)]
        );
        pushToast({ title: `Brought back ${card.display_name}` });
      }
    } catch (err: any) {
      pushToast({ title: "Nothing to undo", body: err.message });
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & Filters */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Campus Discovery</h1>
          <p className="text-xs text-zinc-400">
            Personality-ranked students from your campus. Free likes, free notes, zero paywalls.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleUndo}
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-zinc-900 px-3 py-2 text-xs font-medium text-zinc-300 transition hover:bg-zinc-800 hover:text-white"
            title="Undo last pass"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Undo Pass
          </button>
          <select
            value={intentFilter}
            onChange={(e) => setIntentFilter(e.target.value)}
            className="rounded-xl border border-white/10 bg-zinc-900 px-3 py-2 text-xs text-zinc-200 outline-none focus:border-rose-500"
          >
            <option value="">All Intents</option>
            <option value="dating">Dating</option>
            <option value="friends">Friends</option>
            <option value="activity_partner">Activity Partner</option>
          </select>
          <input
            value={deptFilter}
            onChange={(e) => setDeptFilter(e.target.value)}
            placeholder="Filter department (e.g. CSE)"
            className="rounded-xl border border-white/10 bg-zinc-900 px-3 py-2 text-xs text-zinc-200 placeholder:text-zinc-500 outline-none focus:border-rose-500"
          />
        </div>
      </div>

      {/* Discovery Stack */}
      <div className="mx-auto max-w-md">
        {isLoading ? (
          <div className="flex h-[520px] items-center justify-center rounded-3xl border border-white/10 bg-zinc-900/50 text-sm text-zinc-400">
            Finding compatible students nearby...
          </div>
        ) : !currentCard ? (
          <div className="flex h-[420px] flex-col items-center justify-center rounded-3xl border border-white/10 bg-zinc-900/50 p-8 text-center">
            <Sparkles className="h-10 w-10 text-rose-400" />
            <h3 className="mt-3 text-lg font-semibold text-white">You're all caught up!</h3>
            <p className="mt-1 text-sm text-zinc-400">
              Try clearing your filters, checking Campus Hangouts, or adding a Secret Crush.
            </p>
          </div>
        ) : (
          <AnimatePresence mode="wait">
            <motion.div
              key={currentCard.user_id}
              initial={{ opacity: 0, y: 16, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, x: -40, scale: 0.96 }}
              transition={{ duration: 0.22 }}
              className="overflow-hidden rounded-3xl border border-white/10 bg-zinc-900 shadow-2xl"
            >
              {/* Photo */}
              <div className="relative aspect-[4/4.3] w-full bg-zinc-800">
                {currentCard.photos[0] ? (
                  <img
                    src={currentCard.photos[0].url}
                    alt={currentCard.display_name}
                    className="h-full w-full object-cover"
                  />
                ) : (
                  <div className="flex h-full items-center justify-center text-4xl font-bold text-zinc-500">
                    {currentCard.display_name.slice(0, 2)}
                  </div>
                )}
                <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-zinc-950 via-zinc-950/70 to-transparent p-5">
                  <div className="flex items-center justify-between">
                    <div>
                      <h2 className="text-2xl font-bold text-white">
                        {currentCard.display_name}, {currentCard.age}
                      </h2>
                      <p className="flex items-center gap-1.5 text-xs text-zinc-300">
                        <GraduationCap className="h-3.5 w-3.5 text-rose-400" />
                        {currentCard.degree_level} · {currentCard.department || "Campus Student"} '
                        {String(currentCard.graduation_year).slice(-2)}
                      </p>
                    </div>
                    <div className="rounded-2xl border border-rose-400/30 bg-rose-500/20 px-3 py-1.5 text-center backdrop-blur-md">
                      <span className="block text-sm font-extrabold text-rose-200">
                        {currentCard.compatibility_score}%
                      </span>
                      <span className="text-[10px] text-rose-300">Match</span>
                    </div>
                  </div>
                </div>

                <button
                  onClick={() =>
                    setSafetyTarget({ id: currentCard.user_id, name: currentCard.display_name })
                  }
                  className="absolute right-3 top-3 rounded-full bg-black/50 p-2 text-zinc-300 backdrop-blur-md hover:bg-black/70 hover:text-rose-300"
                  title="Block or Report"
                >
                  <ShieldAlert className="h-4 w-4" />
                </button>
              </div>

              {/* Details */}
              <div className="space-y-4 p-5">
                {currentCard.liked_you_note && (
                  <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
                    <span className="font-semibold">Note from {currentCard.display_name}:</span> "
                    {currentCard.liked_you_note}"
                  </div>
                )}

                <div className="flex flex-wrap gap-1.5">
                  {currentCard.compatibility_reasons.map((r) => (
                    <span
                      key={r}
                      className="rounded-full border border-emerald-500/20 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] text-emerald-300"
                    >
                      {r}
                    </span>
                  ))}
                </div>

                {currentCard.bio && (
                  <p className="text-sm leading-relaxed text-zinc-300">{currentCard.bio}</p>
                )}

                {currentCard.prompts.slice(0, 2).map((p, idx) => (
                  <div key={idx} className="rounded-2xl border border-white/10 bg-zinc-950/60 p-3.5">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                      {p.question}
                    </p>
                    <p className="mt-1 text-sm text-zinc-100">{p.answer}</p>
                  </div>
                ))}

                <div className="flex flex-wrap gap-1.5">
                  {currentCard.interests.map((tag) => (
                    <span
                      key={tag}
                      className="rounded-full bg-white/5 px-2.5 py-1 text-xs text-zinc-300"
                    >
                      {tag}
                    </span>
                  ))}
                </div>

                {/* Action Bar */}
                <div className="flex items-center justify-center gap-4 pt-2">
                  <button
                    onClick={() => handleSwipe(currentCard, "pass")}
                    className="flex h-14 w-14 items-center justify-center rounded-full border border-white/10 bg-zinc-950 text-zinc-400 transition hover:border-zinc-500 hover:text-white"
                    aria-label="Pass"
                  >
                    <X className="h-6 w-6" />
                  </button>
                  <button
                    onClick={() => {
                      setNoteModalCard(currentCard);
                      setNoteText("");
                    }}
                    className="flex h-12 items-center gap-1.5 rounded-full border border-purple-500/30 bg-purple-500/15 px-4 text-xs font-semibold text-purple-200 transition hover:bg-purple-500/25"
                  >
                    <MessageSquarePlus className="h-4 w-4" />
                    Send Note
                  </button>
                  <button
                    onClick={() => handleSwipe(currentCard, "like")}
                    className="flex h-14 w-14 items-center justify-center rounded-full bg-gradient-to-br from-rose-500 to-pink-600 text-white shadow-lg shadow-rose-500/30 transition hover:scale-105"
                    aria-label="Like"
                  >
                    <Heart className="h-6 w-6 fill-white" />
                  </button>
                </div>
              </div>
            </motion.div>
          </AnimatePresence>
        )}
      </div>

      {/* Send Note Modal */}
      {noteModalCard && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-3xl border border-white/10 bg-zinc-900 p-6">
            <h3 className="text-lg font-semibold text-white">
              Send a Note to {noteModalCard.display_name}
            </h3>
            <p className="mt-1 text-xs text-zinc-400">
              Break the ice with a thoughtful note — always 100% free on AfterClass.
            </p>
            <textarea
              rows={3}
              maxLength={280}
              value={noteText}
              onChange={(e) => setNoteText(e.target.value)}
              placeholder="Loved your prompt about Java Green..."
              className="mt-4 w-full rounded-2xl border border-white/10 bg-zinc-950 p-3 text-sm text-white outline-none focus:border-rose-500"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button
                onClick={() => setNoteModalCard(null)}
                className="rounded-xl px-4 py-2 text-xs font-medium text-zinc-400 hover:text-white"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  const card = noteModalCard;
                  setNoteModalCard(null);
                  handleSwipe(card, "super_note", noteText);
                }}
                className="rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-500"
              >
                Like with Note
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Match Celebration Modal */}
      {matchedBanner && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-md">
          <div className="w-full max-w-sm rounded-3xl border border-rose-500/30 bg-zinc-900 p-7 text-center shadow-2xl">
            <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-gradient-to-br from-rose-500 to-purple-600">
              <Heart className="h-8 w-8 fill-white text-white" />
            </div>
            <h3 className="mt-4 text-2xl font-extrabold text-white">It's a Match!</h3>
            <p className="mt-1 text-sm text-zinc-300">
              You and <span className="font-semibold text-white">{matchedBanner.name}</span> are{" "}
              <span className="font-semibold text-rose-300">{matchedBanner.score}% compatible</span>.
            </p>
            <div className="mt-6 flex flex-col gap-2">
              <button
                onClick={() => {
                  const id = matchedBanner.matchId;
                  setMatchedBanner(null);
                  navigate(`/chat/${id}`);
                }}
                className="w-full rounded-xl bg-gradient-to-r from-rose-600 to-purple-600 py-2.5 text-sm font-semibold text-white"
              >
                Send First Message
              </button>
              <button
                onClick={() => setMatchedBanner(null)}
                className="w-full rounded-xl py-2 text-xs font-medium text-zinc-400 hover:text-white"
              >
                Keep Discovering
              </button>
            </div>
          </div>
        </div>
      )}

      {safetyTarget && (
        <SafetyModal
          targetUserId={safetyTarget.id}
          targetName={safetyTarget.name}
          onClose={() => setSafetyTarget(null)}
          onActionComplete={() => queryClient.invalidateQueries({ queryKey: ["discovery"] })}
        />
      )}
    </div>
  );
}
