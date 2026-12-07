import { useEffect, useRef, useState } from "react";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, BellOff, ChevronRight, Coffee, Gamepad2, ShieldAlert } from "lucide-react";
import { InteractionDialog } from "@/components/InteractionDialog";
import { SafetyModal } from "@/components/SafetyModal";
import { ApiError, apiFetch } from "@/lib/api";
import { DateGame } from "./DateGame";
import { AuxRounds, RouletteRound } from "./ExperienceRounds";
import { SurveyRound, TurnRounds, Waiting } from "./GameRounds";
import { gameLabels, gameState, type GameAction, type GameCard, type GameCatalogueItem, type GameDetail, type GameKind, type GamePage } from "./gameTypes";
import "@/styles/games.css";

type GameScope = { scope: "match" | "campus"; conversationId: number | string };
type GameEntry = GameScope & { onSelect: (id: string) => void };

const gameKeys = ({ scope, conversationId }: GameScope) => ["games", scope, conversationId] as const;
const endpoint = ({ scope, conversationId }: GameScope) => `/api/v1/games/${scope}/${conversationId}`;

function useGames(scope: GameScope) {
  return useInfiniteQuery({
    queryKey: [...gameKeys(scope), "list"],
    queryFn: ({ pageParam, signal }) => apiFetch<GamePage>(endpoint(scope) + (pageParam ? `?before=${pageParam}` : ""), { signal }),
    initialPageParam: 0,
    getNextPageParam: (page) => page.next_before ?? undefined,
    gcTime: 0,
    retry: false,
  });
}

export function GameShelf({ scope, conversationId, onSelect }: GameEntry) {
  const list = useGames({ scope, conversationId });
  const page = list.data?.pages[0];
  const nearest = page?.live.length ? Math.min(...page.live.map(row => Date.parse(row.expires_at))) : undefined;
  const refetch = list.refetch;
  useEffect(() => {
    if (!nearest) return;
    const timer = window.setTimeout(() => void refetch(), Math.min(2_147_483_647, Math.max(nearest - Date.now(), 1_000)));
    return () => window.clearTimeout(timer);
  }, [nearest, refetch]);
  if (!page || list.isError) return null;
  const live = page.live.find(game => game.status === "pending" && !game.invited_by_you)
    ?? page.live.find(game => game.status === "ready" || game.your_turn) ?? page.live[0];
  const shared = page.history.filter(game => game.shared_at).sort((a, b) =>
    Date.parse(b.shared_at ?? "") - Date.parse(a.shared_at ?? ""));
  if (!live && !shared.length) return null;
  return <div className="game-shelf" aria-label="Conversation games">
    {live && <button className="game-thread-card" onClick={() => onSelect(live.id)}>
      <Gamepad2 size={20} aria-hidden="true" /><span><strong>{gameLabels[live.kind].title}</strong>
        <small>{gameState(live)}</small></span><ChevronRight size={17} aria-hidden="true" />
    </button>}
    {shared.slice(0, 2).map(game => <button className="game-thread-card" key={game.id} onClick={() => onSelect(game.id)}>
      <Coffee size={20} aria-hidden="true" /><span><strong>Shared date plan</strong>
        <small>Agreed by both players</small></span><ChevronRight size={17} aria-hidden="true" />
    </button>)}
  </div>;
}

function CatalogueCard({ item, busy, invite }: {
  item: GameCatalogueItem; busy: boolean; invite: (rounds: number) => void;
}) {
  const [rounds, setRounds] = useState(item.rounds[0]);
  const Icon = gameLabels[item.kind].icon;
  const unit = ["truths", "favourite", "aux", "roulette"].includes(item.kind) ? "rounds" : "questions";
  return <article className="game-catalogue-card">
    <div className="game-catalogue-heading"><span className="game-tile" data-game={item.kind}><Icon aria-hidden="true" size={21} /></span>
      <div><h3>{item.title}</h3><small>{item.depth} · {item.minutes}</small></div></div>
    <p>{item.description}</p>
    <div className="game-actions">
      {item.rounds.length > 1 && <label className="sr-only" htmlFor={`game-length-${item.kind}`}>{item.title} length</label>}
      {item.rounds.length > 1 && <select id={`game-length-${item.kind}`} value={rounds} disabled={busy}
        onChange={event => setRounds(Number(event.target.value))}>
        {item.rounds.map(count => <option key={count} value={count}>{count} {unit}</option>)}
      </select>}
      <button className="interaction-button primary" disabled={busy} onClick={() => invite(rounds)}
        aria-label={`Invite to ${item.title}`}>Invite</button>
    </div>
  </article>;
}

function GamesList({ games, select }: { games: GameCard[]; select: (id: string) => void }) {
  return <ul className="game-list">
    {games.map(game => {
      const { title, icon: Icon } = gameLabels[game.kind];
      return <li key={game.id}><button className="game-thread-card" onClick={() => select(game.id)}>
        <Icon size={19} aria-hidden="true" /><span><strong>{title}</strong><small>{gameState(game)}</small></span>
        <ChevronRight size={17} aria-hidden="true" />
      </button></li>;
    })}
  </ul>;
}

function GameRoom({ game, partner, busy, act, onReplay, onHide, onReport, onChat, match }: {
  game: GameDetail; partner: string; busy: boolean; act: GameAction; match?: number;
  onReplay: () => void; onHide: () => void; onReport: () => void; onChat: () => void;
}) {
  const [confirm, setConfirm] = useState<"cancel" | "hide">();
  const heading = useRef<HTMLHeadingElement>(null);
  const { title, icon: Icon } = gameLabels[game.kind];
  const { status } = game;
  const playing = status === "active" || status === "ready" || status === "completed";
  useEffect(() => {
    if (!game.questions || status !== "active" || !game.your_turn) heading.current?.focus({ preventScroll: true });
  }, [status, game.round, game.phase, game.your_turn, !!game.questions]);
  return <section className="game-stack game-room">
    <div className="game-room-heading"><span className="game-tile" data-game={game.kind}><Icon size={25} aria-hidden="true" /></span>
      <div><h3 ref={heading} tabIndex={-1}>{title}</h3><p role="status">{gameState(game)}</p></div>
    </div>
    {status === "pending" && <div className="game-stack">
      <p>{game.invited_by_you ? `Waiting for ${partner} to accept.` : `${partner} invited you to play. You can take your turns whenever you have time.`}</p>
      <div className="game-actions">{game.invited_by_you
        ? <button className="interaction-button" disabled={busy} onClick={() => act("withdraw")}>Withdraw invitation</button>
        : <><button className="interaction-button primary" disabled={busy} onClick={() => act("accept")}>Accept invitation</button>
          <button className="interaction-button" disabled={busy} onClick={() => act("decline")}>Decline</button></>}</div>
      <small>Invitation expires {new Date(game.expires_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</small>
    </div>}
    {status === "accepted" && <div className="game-stack">
      <p>Both players have joined. Either of you can start.</p>
      <button className="interaction-button primary" disabled={busy} onClick={() => act("start")}>Start game</button>
    </div>}
    {playing && (game.kind === "date" ? <DateGame game={game} partner={partner} busy={busy} act={act} match={match} />
      : game.kind === "aux" && match ? <AuxRounds key={String(game.round) + game.theme?.id} game={game} partner={partner} busy={busy} act={act} match={match} />
      : game.kind === "roulette" && match ? <RouletteRound game={game} busy={busy} act={act} match={match} />
      : game.kind === "truths" || game.kind === "favourite"
        ? <TurnRounds game={game} partner={partner} busy={busy} act={act} />
        : <SurveyRound game={game} partner={partner} busy={busy} act={act} />)}
    {status === "ready" && <button className="interaction-button primary" disabled={busy} onClick={() => act("reveal")}>
      {game.kind === "roulette" ? "Generate idea" : game.kind === "aux" ? "Reveal tracks" : "Reveal answers"}
    </button>}
    {status === "expired" && <Waiting>This game expired. You can send a new invitation from the catalogue.</Waiting>}
    {status === "cancelled" && <Waiting>This game was cancelled and its answers were removed.</Waiting>}
    <div className="game-actions game-room-footer">
      {status === "completed" && <>
        <button className="interaction-button primary" disabled={busy} onClick={onReplay}>Invite to play again</button>
        <button className="interaction-button" disabled={busy} onClick={() => setConfirm("hide")}>Hide from my history</button>
      </>}
      {(status === "accepted" || status === "active" || status === "ready") &&
        <button className="interaction-button game-quiet" disabled={busy} onClick={() => setConfirm("cancel")}>Leave game</button>}
      {(playing || status === "accepted" || status === "pending" && !game.invited_by_you) &&
        <button className="interaction-button game-quiet" disabled={busy} onClick={onReport}><ShieldAlert size={16} aria-hidden="true" /> Report game</button>}
      <button className="interaction-button" disabled={busy} onClick={onChat}>Continue chatting</button>
    </div>
    {confirm && <div className="game-stack game-confirm">
      <p>{confirm === "hide" ? "Hide this game and any shared plan from your view?" : "Leave the game and remove its answers for both players?"}</p>
      <div className="game-actions">
        <button className="interaction-button" disabled={busy} onClick={() => setConfirm(undefined)}>Go back</button>
        <button className="interaction-button primary" disabled={busy}
          onClick={() => { if (confirm === "hide") onHide(); else act("cancel"); }}>
          {confirm === "hide" ? "Confirm hide game" : "Confirm leave game"}
        </button>
      </div>
    </div>}
  </section>;
}

export function GamesHub({ scope, conversationId, partner, partnerId, initialGame, onlyKind, onClose, onChat = onClose }: GameScope & {
  partner: string; partnerId: number; initialGame?: string; onlyKind?: GameKind; onClose: () => void; onChat?: () => void;
}) {
  const client = useQueryClient();
  const context = { scope, conversationId };
  const path = endpoint(context);
  const list = useGames(context);
  const first = list.data?.pages[0];
  const filter = <T extends { kind: GameKind },>(rows: T[]) => onlyKind ? rows.filter(item => item.kind === onlyKind) : rows;
  const page = first && { ...first, catalogue: filter(first.catalogue), live: filter(first.live),
    history: filter(list.data?.pages.flatMap(item => item.history) ?? []) };
  const [chosenTab, setTab] = useState<"catalogue" | "live" | "history">();
  const [selected, setSelected] = useState(initialGame);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const [report, setReport] = useState(false);
  const sending = useRef(false);
  const retry = useRef<{ key: string; id: string } | undefined>(undefined);
  const detail = useQuery({
    queryKey: [...gameKeys(context), "detail", selected],
    queryFn: ({ signal }) => apiFetch<GameDetail>(`${path}/${selected}`, { signal }),
    enabled: !!selected,
    retry: false,
    gcTime: 0,
  });
  const tab = chosenTab ?? (page?.live.length ? "live" : "catalogue");
  const invalidate = () => client.invalidateQueries({ queryKey: gameKeys(context) });

  function inspect(id?: string) {
    setFailure("");
    setSelected(id);
  }

  async function send(url: string, method: string, payload?: Record<string, unknown>) {
    if (sending.current) return;
    sending.current = true;
    const key = url + JSON.stringify(payload);
    if (retry.current?.key !== key) retry.current = { key, id: crypto.randomUUID() };
    setBusy(true);
    setFailure("");
    try {
      const result = await apiFetch<GameDetail | undefined>(url, {
        method, body: payload ? JSON.stringify(method === "POST" ? { ...payload, client_id: retry.current.id } : payload) : undefined,
      });
      retry.current = undefined;
      if (url === path && result?.id) inspect(result.id);
      if (method === "DELETE") inspect();
    } catch (error) {
      setFailure(error instanceof ApiError ? error.message : "Couldn't reach the game. Check your connection and try again.");
    } finally {
      await invalidate();
      sending.current = false;
      setBusy(false);
    }
  }

  const game = detail.data;
  const act: GameAction = (action, data) => {
    if (game) void send(`${path}/${game.id}/actions`, "POST", {
      action, round: game.round, data, plan_revision: game.plan?.revision,
    });
  };
  const openGame = !!game && !detail.isError && !list.isError;
  return <InteractionDialog title={onlyKind ? gameLabels[onlyKind].title : "Conversation games"} onClose={onClose} closeable={!busy} className="game-dialog">
    {selected && <button className="interaction-button game-back" disabled={busy} onClick={() => inspect()}>
      <ArrowLeft size={16} aria-hidden="true" /> All games</button>}
    {failure && <p className="campus-error" role="alert">{failure}</p>}
    {selected ? (detail.isError || list.isError) ? <div className="game-stack">
      <p role="alert">This game is unavailable. Check your connection or return to the catalogue.</p>
      <button className="interaction-button" onClick={() => { void list.refetch(); void detail.refetch(); }}>Retry loading</button>
    </div> : openGame ? <GameRoom key={game.id} game={game} partner={partner} busy={busy} act={act}
      match={scope === "match" ? Number(conversationId) : undefined}
      onReplay={() => void send(path, "POST", { kind: game.kind, rounds: game.round_count, replay_of: game.id })}
      onHide={() => void send(`${path}/${game.id}/history`, "DELETE")}
      onReport={() => setReport(true)} onChat={onChat} /> : <p role="status">Loading game…</p>
      : <>
        <p className="game-description">Play a round together at your own pace. Both players choose to join.</p>
        <nav className="game-tabs" aria-label="Games sections">
          <button className="interaction-button" aria-pressed={tab === "catalogue"} onClick={() => setTab("catalogue")}>Catalogue</button>
          <button className="interaction-button" aria-pressed={tab === "live"} onClick={() => setTab("live")}>In play{page?.live.length ? ` (${page.live.length})` : ""}</button>
          <button className="interaction-button" aria-pressed={tab === "history"} onClick={() => setTab("history")}>History</button>
        </nav>
        {list.isError ? <div className="game-stack"><p role="alert">Couldn't load games for this conversation.</p>
          <button className="interaction-button" onClick={() => void list.refetch()}>Try again</button></div>
          : !page ? <p role="status">Loading games…</p> : <>
            {tab === "catalogue" && <div className="game-catalogue">{page.catalogue.map(item =>
              <CatalogueCard key={item.kind} item={item} busy={busy}
                invite={(rounds) => void send(path, "POST", { kind: item.kind, rounds })} />)}</div>}
            {tab === "live" && (page.live.length ? <GamesList games={page.live} select={inspect} />
              : <div className="game-stack"><p>No invitations or games in play yet.</p>
                <button className="interaction-button" onClick={() => setTab("catalogue")}>Browse games</button></div>)}
            {tab === "history" && <>
              {page.history.length ? <GamesList games={page.history} select={inspect} />
                : <p>Finished games will appear here.</p>}
              {list.hasNextPage && <button className="interaction-button" disabled={list.isFetchingNextPage}
                onClick={() => void list.fetchNextPage()}>Earlier games</button>}
            </>}
            {(page.muted || page.archived || scope === "campus") && <div className="game-notification-row">
              {(page.muted || page.archived) && <p><BellOff size={16} aria-hidden="true" /> Game notifications are paused.</p>}
              {scope === "campus" && <button className="interaction-button" aria-pressed={page.muted} disabled={busy}
                onClick={() => void send(path + "/notifications", "PUT", { muted: !page.muted })}>Mute game notifications</button>}
            </div>}
          </>}
      </>}
    {report && openGame && <SafetyModal targetUserId={partnerId} targetName={partner} onClose={() => setReport(false)}
      reportTitle="Report a game" reportPath={`${path}/${game.id}/report`} />}
  </InteractionDialog>;
}
