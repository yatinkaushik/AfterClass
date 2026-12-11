import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ChevronDown,
  GraduationCap,
  Heart,
  MessageSquarePlus,
  ShieldCheck,
  RotateCcw,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { InteractionDialog } from "@/components/InteractionDialog";
import { PhotoCaption, ProfileDetails, type LikedItem } from "@/components/ProfileDetails";
import { MatchReveal } from "@/components/MatchReveal";
import { SafetyModal } from "@/components/SafetyModal";
import { MomentPreviewStrip } from "@/components/moments/MomentDisplay";
import { useAuthStore } from "@/stores/authStore";
import { campusFeatures, useFeatures } from "@/lib/features";
import type { DiscoveryCard } from "@/types/api";
import "@/styles/discovery-collections.css";

const collections = [
  ["for-you", "For You", "A mix of campus profiles based on what you have in common."],
  ["most-compatible", "Most Compatible", "One personalized recommendation each campus day."],
  ["standouts", "Standouts", "Students with something to say and something in common with you."],
  ["same-frequency", "Same Frequency", "Students who share your artists, tracks or genres."],
  ["common-ground", "Common Ground", "Shared hobbies, interests and ambitions."],
  ["new-faces", "New Faces", "Students who recently completed their profiles."],
  ["second-chance", "Second Chance", "Revisit eligible profiles you previously passed."],
] as const;
type Collection = typeof collections[number][0];
const collectionFlags: Partial<Record<Collection, string>> = {
  standouts: "standouts", "same-frequency": "same_frequency", "common-ground": "extra_collections",
  "new-faces": "extra_collections", "second-chance": "extra_collections",
};

interface DiscoveryPage {
  cards: DiscoveryCard[];
  next_cursor: string | null;
  refresh_at: string;
  day: string;
  has_dealbreakers: boolean;
}

export function DiscoverPage() {
  const queryClient = useQueryClient();
  const flags = useFeatures();
  const visibleCollections = collections.filter(([key]) => !collectionFlags[key] || flags[collectionFlags[key]!]);
  const shortcuts = [
    ["weekly_pick", "/weekly-pick", "Weekly Pick"], ["blind_match", "/blind-match", "Blind Match"],
    ["double_dates", "/double-dates", "Double Dates"], ["hangouts", "/activities", "Campus Hangouts"],
  ].filter(([feature]) => flags[feature]);
  const extras = [
    [campusFeatures.some((feature) => flags[feature]), "/campus", "Campus Hub"],
    [flags.daily_question, "/daily-question", "Daily Question"], [flags.campus_date_ideas, "/date-ideas", "Campus Date Ideas"],
    [flags.music_chemistry, "/music", "Music after class"], [flags.date_planning, "/date-experiences", "Date experiences"],
  ].filter(([enabled]) => enabled);
  const pushToast = useAuthStore((s) => s.pushToast);

  const [selectedCollection, setCollection] = useState<Collection>(() =>
    new URLSearchParams(window.location.search).get("collection") === "same-frequency" ? "same-frequency" : "for-you");
  const collection = visibleCollections.some(([key]) => key === selectedCollection) ? selectedCollection : "for-you";
  const [cursor, setCursor] = useState<string | null>(null);
  const recent = useRef<number[]>([]);
  const [deferProfiles, setDeferProfiles] = useState<number[]>([]);
  const [photoSelection, setPhotoSelection] = useState<{ userId: number; index: number }>();
  const filterDialog = useRef<HTMLDialogElement>(null);
  const photoGesture = useRef<{ id: number; userId: number; x: number; y: number }>(null);
  const actionPending = useRef(false);
  const [isPending, setIsPending] = useState(false);
  const [draftIntent, setDraftIntent] = useState("");
  const [music, setMusic] = useState("");
  const [draftMusic, setDraftMusic] = useState("");
  const [draftDepartment, setDraftDepartment] = useState("");
  const [intentFilter, setIntentFilter] = useState<string>("");
  const [deptFilter, setDeptFilter] = useState<string>("");
  const [noteModalCard, setNoteModalCard] = useState<DiscoveryCard | null>(null);
  const [noteItem, setNoteItem] = useState<LikedItem>();
  const [noteText, setNoteText] = useState("");
  const [safetyTarget, setSafetyTarget] = useState<{ id: number; name: string; voiceId?: string } | null>(null);
  const [matchedBanner, setMatchedBanner] = useState<{
    card: DiscoveryCard;
    matchId: number;
  } | null>(null);

  const queryKey = ["discovery", collection, intentFilter, deptFilter, music, cursor];
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey,
    queryFn: () => {
      const params = new URLSearchParams();
      if (music && flags.music_chemistry) params.set("music", music);
      if (intentFilter) params.set("intent", intentFilter);
      if (deptFilter) params.set("department", deptFilter);
      if (cursor) params.set("cursor", cursor);
      return apiFetch<DiscoveryPage>(`/api/v1/discovery/collection/${collection}?${params}`);
    },
  });
  const [label, description] = collections.find(([key]) => key === collection)!.slice(1);
  const cards = data?.cards ?? [];
  const currentCard = collection === "most-compatible" ? cards[0] :
    (cards.find(card => !deferProfiles.includes(card.user_id)) ?? cards[0]);
  const currentId = currentCard?.user_id;
  useEffect(() => {
    if (currentId !== undefined) recent.current = [currentId, ...recent.current.filter(id => id !== currentId)].slice(0, 5);
  }, [currentId]);
  useEffect(() => {
    if (!data?.refresh_at) return;
    const timer = window.setTimeout(() => {
      recent.current = [];
      setDeferProfiles([]);
      setCursor(null);
      void queryClient.invalidateQueries({ queryKey: ["discovery"] });
    }, Math.max(1000, new Date(data.refresh_at).getTime() - Date.now() + 250));
    return () => window.clearTimeout(timer);
  }, [data?.refresh_at, queryClient]);

  const photoIndex = currentCard && photoSelection?.userId === currentCard.user_id
    ? Math.min(photoSelection.index, Math.max(0, currentCard.photos.length - 1))
    : 0;
  const heroPhoto = currentCard?.photos[photoIndex];

  const handleSwipe = async (
    card: DiscoveryCard,
    action: "like" | "pass" | "super_note",
    note?: string,
    item?: LikedItem
  ) => {
    if (actionPending.current || currentId !== card.user_id) return;
    actionPending.current = true;
    setIsPending(true);
    try {
      const res = await apiFetch<{
        new_match: boolean;
        match_id: number | null;
      }>("/api/v1/discovery/swipe", {
        method: "POST",
        body: JSON.stringify({
          target_user_id: card.user_id,
          collection,
          daily_period: collection === "most-compatible" ? data?.day : undefined,
          browse_intent: intentFilter === "friends" || intentFilter === "activity_partner" ? intentFilter : undefined,
          action,
          note: note || null,
          liked_item_type: item?.type,
          liked_item_ref: item?.ref,
        }),
      });
      queryClient.setQueriesData<DiscoveryPage>(
        { queryKey: ["discovery"] },
        previous => previous && { ...previous, cards: previous.cards.filter(entry => entry.user_id !== card.user_id) },
      );
      queryClient.invalidateQueries({ queryKey: ["likes"] });
      if (res.new_match && res.match_id) {
        setMatchedBanner({ card, matchId: res.match_id });
        queryClient.invalidateQueries({ queryKey: ["matches"] });
      }
    } catch (err: any) {
      pushToast({ title: "Action failed", body: err.message, tone: "error" });
      void refetch();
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
            event.target.closest("input, textarea, select, audio, dialog, .discovery-collections")))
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

  function openNote(card: DiscoveryCard, item?: LikedItem) {
    setNoteItem(item);
    setNoteText("");
    setNoteModalCard(card);
  }

  function itemActions(card: DiscoveryCard, item: LikedItem, label: string) {
    return <div className="rich-story-actions">
      <button type="button" className="interaction-button" disabled={isPending}
        aria-label={item.type === "prompt" ? `Like prompt: ${label}` : `Like ${label}`}
        onClick={() => void handleSwipe(card, "like", undefined, item)}>
        <Heart size={16} aria-hidden="true" /> {item.type === "prompt" ? "Like prompt" : `Like ${label}`}
      </button>
      <button type="button" className="interaction-button" disabled={isPending}
        aria-label={`Comment on ${label}`} onClick={() => openNote(card, item)}>Comment</button>
    </div>;
  }

  const handleUndo = async () => {
    if (actionPending.current) return;
    actionPending.current = true;
    setIsPending(true);
    try {
      const card = await apiFetch<DiscoveryCard | null>("/api/v1/discovery/undo", {
        method: "POST",
      });
      if (card) {
        if (!intentFilter && !deptFilter && !music && collection === "for-you" && !cursor) {
          setDeferProfiles([]);
          queryClient.setQueryData<DiscoveryPage>(queryKey, previous => previous && {
            ...previous, cards: [card, ...previous.cards.filter(entry => entry.user_id !== card.user_id)],
          });
        } else {
          setCursor(null);
          await queryClient.invalidateQueries({ queryKey: ["discovery"] });
        }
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
    <div className="space-y-3 pb-24 md:space-y-5">
      <header className="discovery-heading">
        <h1>Discover</h1>
        <div className="discovery-tools">
          <button
            type="button"
            disabled={isPending || collection !== "for-you"}
            onClick={handleUndo}
            className="interaction-button"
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
              setDraftMusic(music);
              filterDialog.current?.showModal();
            }}
            className="interaction-button"
          >
            <SlidersHorizontal className="size-4" /> Filters{(intentFilter || deptFilter || music) && " (active)"}
          </button>
        </div>
      </header>
      {(shortcuts.length > 0 || extras.length > 0) && <nav className="discovery-shortcuts" aria-label="Campus experiences">
        {shortcuts.map(([, path, title]) => <Link key={path} to={path}>{title}</Link>)}
        {extras.length > 0 && <details onKeyDown={event => {
          if (event.key !== "Escape" || !event.currentTarget.open) return;
          event.preventDefault();
          event.currentTarget.open = false;
          event.currentTarget.querySelector("summary")?.focus();
        }} onBlur={event => {
          if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false;
        }}>
          <summary>Campus extras <ChevronDown size={14} aria-hidden="true" /></summary>
          <div className="discovery-extras-menu ac-panel">
            {extras.map(([, path, title]) => <Link key={String(path)} className="interaction-button" to={String(path)}>{title}</Link>)}
          </div>
        </details>}
      </nav>}

      {flags.campus_moments && <MomentPreviewStrip />}
      <nav className="discovery-collections" aria-label="Discovery collections">
        {visibleCollections.map(([key, name]) => <button key={key} type="button"
          className="interaction-button" aria-pressed={collection === key} disabled={isPending}
          onClick={() => {
            if (key !== collection) {
              setCollection(key);
              setCursor(null);
              setDeferProfiles(recent.current);
            }
          }}>{name}</button>)}
      </nav>
      {collection !== "for-you" && <div className="discovery-collection-header">
        <h2 className="font-bold">{label}</h2>
        <p>{currentCard?.compatibility_reasons[0] ?? description}</p>
        {collection === "most-compatible" && <p>Refreshes at campus midnight.</p>}
      </div>}
      {data?.has_dealbreakers && <p className="text-sm text-[var(--ac-muted)]">
        Your dealbreakers can reduce the number of profiles available. <Link className="underline" to="/profile?section=privacy">Edit matching preferences</Link>
      </p>}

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
            setMusic(draftMusic.trim());
            setCursor(null);
            setDeferProfiles([]);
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
          {flags.music_chemistry && <label className="block space-y-1 text-sm font-medium">
            <span>Music</span>
            <input value={draftMusic} maxLength={80} onChange={(event) => setDraftMusic(event.target.value)}
              placeholder="Artist, genre or track" className="ac-control block w-full rounded-xl p-3" />
          </label>}
          <p className="text-sm text-[var(--ac-muted)]">Filters narrow this view. Your dealbreakers still apply.</p>
          <div className="flex justify-end gap-2">
            <button type="button" className="ac-control rounded-xl px-4 py-2 text-sm" onClick={() => {
              setDraftIntent("");
              setDraftDepartment("");
              setDraftMusic("");
            }}>Clear filters</button>
            <button type="submit" className="ac-primary rounded-xl px-4 py-2 text-sm font-semibold">Apply filters</button>
          </div>
        </form>
      </dialog>

      {/* Discovery Stack */}
      <div className="mx-auto max-w-md">
        {isLoading ? (
          <div role="status" className="flex h-[clamp(13rem,42svh,25rem)] items-center justify-center rounded-3xl ac-panel text-sm text-[var(--ac-muted)]">
            Loading profiles for this collection…
          </div>
        ) : isError ? (
          <div className="ac-panel rounded-3xl p-6 text-center">
            <p role="alert">Couldn’t load this collection.</p>
            <button className="interaction-button mt-2" onClick={() => void refetch()}>Try again</button>
          </div>
        ) : !currentCard ? (
          <div className="flex min-h-48 flex-col items-center justify-center rounded-3xl ac-panel p-6 text-center">
            <Sparkles className="size-8 text-[var(--ac-lavender)]" aria-hidden="true" />
            <h3 className="mt-3 font-semibold">{data?.next_cursor ? "Ready to see more?" :
              collection === "most-compatible" ? "No recommendation available today" : "You’re all caught up"}</h3>
            <p className="mt-1 text-sm text-[var(--ac-muted)]">
              {data?.next_cursor ? "Continue to the next group of campus profiles." :
                collection === "most-compatible" ? "Check back after campus midnight, or explore another collection." :
                collection === "second-chance" ? "Eligible profiles you pass can appear here." :
                "Try another collection or adjust your Discovery filters."}
            </p>
            {data?.next_cursor && <button className="interaction-button mt-3" onClick={() => setCursor(data.next_cursor)}>
              Find more profiles
            </button>}
          </div>
        ) : (
            <div
              key={currentCard.user_id}
              className="discovery-card overflow-hidden rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] shadow-2xl"
            >
              {/* Photo */}
              <div
                data-testid="discovery-photo"
                onPointerDown={event => {
                  if (!event.isPrimary || event.button !== 0 || (event.target as Element).closest("button, a")) return;
                  photoGesture.current = { id: event.pointerId, userId: currentCard.user_id, x: event.clientX, y: event.clientY };
                  event.currentTarget.setPointerCapture(event.pointerId);
                }}
                onPointerUp={event => {
                  const start = photoGesture.current;
                  if (start?.id !== event.pointerId) return;
                  photoGesture.current = null;
                  if (start.userId !== currentCard.user_id) return;
                  const x = event.clientX - start.x;
                  const y = event.clientY - start.y;
                  if (Math.abs(x) >= 65 && Math.abs(x) > Math.abs(y) * 1.3) void handleSwipe(currentCard, x > 0 ? "like" : "pass");
                }}
                onLostPointerCapture={event => {
                  if (photoGesture.current?.id === event.pointerId) photoGesture.current = null;
                }}
                className={`relative w-full touch-pan-y select-none bg-[var(--ac-surface-2)] ${collection === "for-you"
                  ? "h-[clamp(13rem,42svh,25rem)]" : "h-[clamp(11rem,32svh,25rem)] sm:h-[clamp(13rem,42svh,25rem)]"}`}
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
                        {currentCard.photo_verified && <ShieldCheck className="ml-2 inline size-5" aria-label="Photo checked by campus moderation" />}
                      </h2>
                      <p className="flex items-center gap-1.5 text-xs text-zinc-300">
                        <GraduationCap className="h-3.5 w-3.5 text-rose-400" />
                        {[currentCard.degree_level, currentCard.department || "Campus Student", currentCard.graduation_year].filter(Boolean).join(" "+String.fromCharCode(183)+" ")}
                      </p>
                    </div>
                  </div>
                </div>

                {currentCard.photos.length > 1 && (
                  <div className="absolute left-3 top-3 flex max-w-[calc(100%-8rem)] flex-wrap rounded-2xl bg-black/55 px-1">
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
                    className="absolute right-16 top-3 grid size-11 place-items-center rounded-full bg-black/70 text-white"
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
                  className="absolute right-3 top-3 grid size-11 place-items-center rounded-full bg-black/65 text-white hover:bg-black/80"
                  aria-label="Block or Report"
                >
                  <ShieldAlert className="h-4 w-4" />
                </button>
              </div>

              {heroPhoto && <div className="px-5 py-3">
                <PhotoCaption photo={heroPhoto} />
                <button type="button" className="interaction-button mt-2" disabled={isPending}
                  onClick={() => openNote(currentCard, { type: "photo", ref: heroPhoto.id })}>Comment on photo</button>
              </div>}
              {currentCard.prompts[0] && <div className="rich-teaser">
                <span>{currentCard.prompts[0].question}</span><strong>{currentCard.prompts[0].answer}</strong>
              </div>}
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

                  <ProfileDetails card={currentCard} skipPhotoId={heroPhoto?.id}
                    actions={(item, label) => itemActions(currentCard, item, label)}
                    onReportVoice={voiceId => setSafetyTarget({ id: currentCard.user_id, name: currentCard.display_name, voiceId })} />
                </div>
              </details>
            </div>
        )}
      </div>

      {currentCard && (
        <div className="fixed inset-x-0 bottom-[var(--ac-mobile-nav)] z-20 flex items-center justify-center gap-4 border-t border-[var(--ac-border)] bg-[var(--ac-surface)] px-4 py-2 lg:bottom-4 lg:left-[calc(50%+8rem)] lg:right-auto lg:w-[min(28rem,calc(100vw-18rem))] lg:-translate-x-1/2 lg:rounded-3xl lg:border">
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
            onClick={() => openNote(currentCard)}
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

      {noteModalCard && <InteractionDialog title={noteItem ? "Send a comment" : `Send a Note to ${noteModalCard.display_name}`}
        onClose={() => setNoteModalCard(null)}>
        <form className="grid gap-4" onSubmit={event => {
          event.preventDefault();
          if (!noteText.trim()) return;
          void handleSwipe(noteModalCard, "super_note", noteText.trim(), noteItem);
          setNoteModalCard(null);
        }}>
          <label className="grid gap-1.5">{noteItem ? "Comment" : "Note"}
            <textarea className="ac-control rounded-xl p-3" rows={3} maxLength={280} required value={noteText}
              onChange={event => setNoteText(event.target.value)} placeholder="Loved your prompt about Java Green..." />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="interaction-button" onClick={() => setNoteModalCard(null)}>Cancel</button>
            <button className="interaction-button primary" disabled={!noteText.trim() || isPending}>Like with Note</button>
          </div>
        </form>
      </InteractionDialog>}

      {matchedBanner && <MatchReveal {...matchedBanner} onClose={() => setMatchedBanner(null)} />}

      {safetyTarget && (
        <SafetyModal
          targetUserId={safetyTarget.id}
          targetName={safetyTarget.name}
          voiceId={safetyTarget.voiceId}
          onClose={() => setSafetyTarget(null)}
          onActionComplete={() => queryClient.invalidateQueries({ queryKey: ["discovery"] })}
        />
      )}
    </div>
  );
}
