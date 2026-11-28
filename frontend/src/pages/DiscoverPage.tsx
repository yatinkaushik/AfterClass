import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  GraduationCap,
  Heart,
  MessageSquarePlus,
  RotateCcw,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { SafetyModal } from "@/components/SafetyModal";
import { useAuthStore } from "@/stores/authStore";
import type { DiscoveryCard } from "@/types/api";

type LikedItem = { type: "photo" | "prompt"; ref: string };

export function DiscoverPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const pushToast = useAuthStore((s) => s.pushToast);

  const [photoSelection, setPhotoSelection] = useState<{ userId: number; index: number }>();
  const filterDialog = useRef<HTMLDialogElement>(null);
  const actionPending = useRef(false);
  const [isPending, setIsPending] = useState(false);
  const [draftIntent, setDraftIntent] = useState("");
  const [draftDepartment, setDraftDepartment] = useState("");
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
  const photoIndex = currentCard && photoSelection?.userId === currentCard.user_id
    ? Math.min(photoSelection.index, Math.max(0, currentCard.photos.length - 1))
    : 0;

  const handleSwipe = async (
    card: DiscoveryCard,
    action: "like" | "pass" | "super_note",
    note?: string,
    item?: LikedItem
  ) => {
    if (actionPending.current ||
      queryClient.getQueryData<DiscoveryCard[]>(["discovery", intentFilter, deptFilter])?.[0]?.user_id !== card.user_id
    ) return;
    actionPending.current = true;
    setIsPending(true);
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
          liked_item_type: item?.type,
          liked_item_ref: item?.ref,
        }),
      });
      queryClient.setQueriesData<DiscoveryCard[]>(
        { queryKey: ["discovery"] },
        (previous) => previous?.filter((entry) => entry.user_id !== card.user_id)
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
    } finally {
      actionPending.current = false;
      setIsPending(false);
    }
  };

  useEffect(() => {
    if (!currentCard || noteModalCard || safetyTarget || matchedBanner) return;

    function onKeyDown(event: KeyboardEvent) {
      if (
        event.defaultPrevented || event.repeat || event.altKey || event.ctrlKey ||
        event.metaKey || event.shiftKey || filterDialog.current?.open ||
        (event.target instanceof HTMLElement &&
          (event.target.isContentEditable ||
            event.target.closest("input, textarea, select")))
      ) return;

      const action = event.key === "ArrowLeft" ? "pass" : event.key === "ArrowRight" ? "like" : null;
      if (action && currentCard) {
        event.preventDefault();
        void handleSwipe(currentCard, action);
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  const handleUndo = async () => {
    if (actionPending.current) return;
    actionPending.current = true;
    setIsPending(true);
    try {
      const card = await apiFetch<DiscoveryCard | null>("/api/v1/discovery/undo", {
        method: "POST",
      });
      if (card) {
        const filtered = Boolean(intentFilter || deptFilter);
        if (!filtered) {
          queryClient.setQueryData<DiscoveryCard[]>(
            ["discovery", "", ""],
            (previous = []) => [card, ...previous.filter((entry) => entry.user_id !== card.user_id)]
          );
        }
        await queryClient.invalidateQueries({
          queryKey: ["discovery"],
          refetchType: filtered ? "active" : "none",
        });
        pushToast({ title: `Undid your pass on ${card.display_name}` });
      }
    } catch (err: any) {
      pushToast({ title: "Nothing to undo", body: err.message });
    } finally {
      actionPending.current = false;
      setIsPending(false);
    }
  };

  return (
    <div className="space-y-4 pb-20 md:space-y-6 md:pb-0">
      {/* Header & Filters */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Discover</h1>
          <Link to="/activities" className="inline-flex min-h-9 items-center text-sm font-semibold text-[var(--ac-lavender)]">
            Campus Hangouts
          </Link>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={isPending}
            onClick={handleUndo}
            className="inline-flex items-center gap-1.5 rounded-xl ac-control min-h-10 px-3 py-2 text-sm font-semibold"
            title="Undo last pass"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Undo Pass
          </button>
          <button
            type="button"
            disabled={isPending}
            onClick={() => {
              setDraftIntent(intentFilter);
              setDraftDepartment(deptFilter);
              filterDialog.current?.showModal();
            }}
            className="ac-control inline-flex min-h-10 items-center gap-2 rounded-xl px-3 text-sm font-semibold"
          >
            <SlidersHorizontal className="size-4" /> Filters{(intentFilter || deptFilter) && " (active)"}
          </button>
        </div>
      </div>

      <dialog
        ref={filterDialog}
        aria-labelledby="discovery-filters"
        className="ac-panel fixed inset-x-0 top-auto bottom-0 m-0 max-h-[90dvh] w-full max-w-none overflow-y-auto rounded-t-3xl p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] backdrop:bg-black/65 sm:inset-0 sm:m-auto sm:h-fit sm:max-w-md sm:rounded-3xl"
      >
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            setIntentFilter(draftIntent);
            setDeptFilter(draftDepartment.trim());
            filterDialog.current?.close();
          }}
        >
          <div className="flex items-center justify-between">
            <h2 id="discovery-filters" className="text-xl font-bold">Discovery filters</h2>
            <button type="button" aria-label="Close filters" className="ac-control rounded-full p-2" onClick={() => filterDialog.current?.close()}>
              <X className="size-5" />
            </button>
          </div>
          <label className="block space-y-1 text-sm font-medium">
            <span>Discovery intent</span>
            <select value={draftIntent} onChange={(event) => setDraftIntent(event.target.value)} className="ac-control block w-full rounded-xl p-3">
              <option value="">All intents</option>
              <option value="dating">Dating</option>
              <option value="friends">Friends</option>
              <option value="activity_partner">Activity partner</option>
            </select>
          </label>
          <label className="block space-y-1 text-sm font-medium">
            <span>Department</span>
            <input value={draftDepartment} onChange={(event) => setDraftDepartment(event.target.value)} placeholder="e.g. CSE" className="ac-control block w-full rounded-xl p-3" />
          </label>
          <div className="flex justify-end gap-2">
            <button type="button" className="ac-control rounded-xl px-4 py-2 text-sm" onClick={() => {
              setDraftIntent("");
              setDraftDepartment("");
            }}>Clear filters</button>
            <button type="submit" className="ac-primary rounded-xl px-4 py-2 text-sm font-semibold">Apply filters</button>
          </div>
        </form>
      </dialog>

      {/* Discovery Stack */}
      <div className="mx-auto max-w-md">
        {isLoading ? (
          <div className="flex h-[clamp(13rem,42svh,25rem)] items-center justify-center rounded-3xl ac-panel text-sm text-[var(--ac-muted)]">
            Finding compatible students nearby...
          </div>
        ) : !currentCard ? (
          <div className="flex h-[clamp(13rem,42svh,25rem)] flex-col items-center justify-center rounded-3xl ac-panel p-8 text-center">
            <Sparkles className="h-10 w-10 text-rose-400" />
            <h3 className="mt-3 text-lg font-semibold">You're all caught up!</h3>
            <p className="mt-1 text-sm text-[var(--ac-muted)]">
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
              className="overflow-hidden rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] shadow-2xl"
            >
              {/* Photo */}
              <motion.div
                data-testid="discovery-photo"
                onPanEnd={(_, info) => {
                  if (Math.abs(info.offset.x) >= 65 && Math.abs(info.offset.x) > Math.abs(info.offset.y) * 1.3) {
                    void handleSwipe(currentCard, info.offset.x > 0 ? "like" : "pass");
                  }
                }}
                className="relative h-[clamp(13rem,42svh,25rem)] w-full touch-pan-y select-none bg-[var(--ac-surface-2)]"
              >
                {currentCard.photos[photoIndex] ? (
                  <img
                    draggable={false}
                    src={currentCard.photos[photoIndex].url}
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

                {currentCard.photos.length > 1 && (
                  <div className="absolute left-3 top-3 flex gap-1 rounded-full bg-black/55 px-1">
                    {currentCard.photos.map((photo, index) => (
                      <button
                        key={photo.id}
                        onPointerDown={(event) => event.stopPropagation()}
                        type="button"
                        aria-label={`Show photo ${index + 1}`}
                        aria-pressed={index === photoIndex}
                        onClick={() => setPhotoSelection({ userId: currentCard.user_id, index })}
                        className="grid size-8 place-items-center rounded-full"
                      >
                        <span className={`h-1 w-4 rounded-full ${index === photoIndex ? "bg-white" : "bg-white/40"}`} />
                      </button>
                    ))}
                  </div>
                )}

                {currentCard.photos[photoIndex] && (
                  <button
                    type="button"
                    disabled={isPending}
                    onPointerDown={(event) => event.stopPropagation()}
                    onClick={() => handleSwipe(currentCard, "like", undefined, {
                      type: "photo",
                      ref: currentCard.photos[photoIndex].id,
                    })}
                    className="absolute right-14 top-3 rounded-full bg-black/70 p-2 text-white"
                    aria-label="Like this photo"
                  >
                    <Heart className="size-5" />
                  </button>
                )}

                <button
                  onPointerDown={(event) => event.stopPropagation()}
                  onClick={() =>
                    setSafetyTarget({ id: currentCard.user_id, name: currentCard.display_name })
                  }
                  className="absolute right-3 top-3 rounded-full bg-black/50 p-2 text-zinc-300 backdrop-blur-md hover:bg-black/70 hover:text-rose-300"
                  title="Block or Report"
                >
                  <ShieldAlert className="h-4 w-4" />
                </button>
              </motion.div>

              {/* Details */}
              <details>
                <summary className="cursor-pointer px-5 py-3 text-sm font-semibold text-[var(--ac-lavender)]">
                  Profile details
                </summary>
                <div className="space-y-4 px-5 pb-5">
                  {currentCard.liked_you_note && (
                    <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-[var(--ac-rose-ink)]">
                      <span className="font-semibold">Note from {currentCard.display_name}:</span> "
                      {currentCard.liked_you_note}"
                    </div>
                  )}

                  <div className="flex flex-wrap gap-1.5">
                    {currentCard.compatibility_reasons.map((r) => (
                      <span
                        key={r}
                        className="rounded-full border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-2.5 py-0.5 text-[11px]"
                      >
                        {r}
                      </span>
                    ))}
                  </div>

                  {currentCard.bio && (
                    <p className="text-sm leading-relaxed text-[var(--ac-text)]">{currentCard.bio}</p>
                  )}

                  {currentCard.prompts.map((p, idx) => (
                    <div key={idx} className="rounded-2xl ac-control p-3.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ac-muted)]">
                        {p.question}
                      </p>
                      <p className="mt-1 text-sm">{p.answer}</p>
                      <button
                        type="button"
                        disabled={isPending}
                        onClick={() => handleSwipe(currentCard, "like", undefined, {
                          type: "prompt",
                          ref: p.question,
                        })}
                        className="ac-control mt-2 inline-flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold"
                        aria-label={`Like prompt: ${p.question}`}
                      >
                        <Heart className="size-4" /> Like prompt
                      </button>
                    </div>
                  ))}

                  <div className="flex flex-wrap gap-1.5">
                    {currentCard.interests.map((tag) => (
                      <span
                        key={tag}
                        className="rounded-full ac-control px-2.5 py-1 text-xs"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>
              </details>
            </motion.div>
          </AnimatePresence>
        )}
      </div>

      {currentCard && (
        <div className="fixed inset-x-0 bottom-[var(--ac-mobile-nav)] z-20 flex items-center justify-center gap-4 border-t border-[var(--ac-border)] bg-[var(--ac-bg)] px-4 py-2 md:static md:mx-auto md:max-w-md md:rounded-3xl md:border md:bg-[var(--ac-surface)]">
          <button
            disabled={isPending}
            onClick={() => handleSwipe(currentCard, "pass")}
            className="flex h-14 w-14 items-center justify-center rounded-full ac-control"
            aria-label="Pass"
            aria-keyshortcuts="ArrowLeft"
            title="Pass (left arrow)"
          >
            <X className="h-6 w-6" />
          </button>
          <button
            disabled={isPending}
            onClick={() => {
              setNoteModalCard(currentCard);
              setNoteText("");
            }}
            className="flex h-12 items-center gap-1.5 rounded-full ac-control px-4 text-sm font-semibold text-[var(--ac-lavender)]"
          >
            <MessageSquarePlus className="h-4 w-4" />
            Send Note
          </button>
          <button
            disabled={isPending}
            onClick={() => handleSwipe(currentCard, "like")}
            className="flex h-14 w-14 items-center justify-center rounded-full ac-primary transition hover:scale-105"
            aria-label="Like"
            aria-keyshortcuts="ArrowRight"
            title="Like (right arrow)"
          >
            <Heart className="h-6 w-6 fill-current" />
          </button>
        </div>
      )}

      {/* Send Note Modal */}
      {noteModalCard && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-3xl ac-panel p-6">
            <h3 className="text-lg font-semibold">
              Send a Note to {noteModalCard.display_name}
            </h3>
            <p className="mt-1 text-xs text-[var(--ac-muted)]">
              Break the ice with a thoughtful note — always 100% free on AfterClass.
            </p>
            <textarea
              rows={3}
              maxLength={280}
              value={noteText}
              onChange={(e) => setNoteText(e.target.value)}
              placeholder="Loved your prompt about Java Green..."
              className="mt-4 w-full rounded-2xl ac-control p-3 text-sm outline-none focus:border-rose-500"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button
                onClick={() => setNoteModalCard(null)}
                className="ac-control rounded-xl px-4 py-2 text-xs font-medium"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  const card = noteModalCard;
                  setNoteModalCard(null);
                  handleSwipe(card, "super_note", noteText);
                }}
                className="ac-primary rounded-xl px-4 py-2 text-xs font-semibold"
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
            <h3 className="mt-4 text-2xl font-extrabold">It's a Match!</h3>
            <p className="mt-1 text-sm text-[var(--ac-muted)]">
              You and <span className="font-semibold">{matchedBanner.name}</span> are{" "}
              <span className="font-semibold text-[var(--ac-rose-ink)]">{matchedBanner.score}% compatible</span>.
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
