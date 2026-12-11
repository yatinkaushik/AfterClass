import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AddTrackDialog, TrackDisplay, TrackFields } from "@/components/experiences/MusicControls";
import { ReflectionDialog } from "@/components/experiences/ReflectionDialog";
import { useFeatures } from "@/lib/features";
import { blankTrack, musicReactions, useExperienceAction, type Reaction } from "@/components/experiences/data";
import { Waiting } from "./GameRounds";
import type { GameAction, GameDetail, RouletteChoices } from "./gameTypes";

export function AuxRounds({ game, partner, busy, act, match }: {
  game: GameDetail; partner: string; busy: boolean; act: GameAction; match: number;
}) {
  const { playlists } = useFeatures();
  const [track, setTrack] = useState(blankTrack);
  const [theme, setTheme] = useState("");
  const [pick, setPick] = useState<{ number: number; side: "you" | "partner" }>();
  const [shared, setShared] = useState(false);
  const clientId = useRef<string>(null);
  const share = useExperienceAction();
  return <div className="game-stack">
    {game.status !== "completed" && <div className="experience-card">
      <p className="experience-muted">Theme {game.round} of {game.round_count}</p>
      <h3>{game.theme?.prompt}</h3>
      {game.available_themes && game.available_themes.length > 0 && <form className="experience-fields" onSubmit={event => {
        event.preventDefault();
        if (theme) act("choose_theme", { theme_id: theme });
      }}>
        <label>Change theme<select value={theme} onChange={event => setTheme(event.target.value)}>
          <option value="">Choose a different theme</option>
          {game.available_themes.map(item => <option key={item.id} value={item.id}>{item.prompt}</option>)}
        </select></label>
        <button className="interaction-button" disabled={busy || !theme}>Use this theme</button>
      </form>}
      {game.your_turn && game.theme ? <form className="experience-fields" onSubmit={event => {
        event.preventDefault();
        act("submit", { theme_id: game.theme!.id, track });
      }}>
        <TrackFields track={track} onChange={setTrack} />
        <div className="experience-actions">
          <button className="interaction-button primary" disabled={busy}>Submit my track</button>
          <button type="button" className="interaction-button" disabled={busy}
            onClick={() => act("submit", { theme_id: game.theme!.id, track: null })}>Skip theme</button>
        </div>
      </form> : <Waiting>{game.status === "ready" ? "Both choices are ready. Reveal when you want to compare them."
        : "Your choice is saved privately until the reveal."}</Waiting>}
    </div>}
    {(game.aux_rounds ?? []).map(round => <section className="experience-card" key={round.number}>
      <h3>{round.theme}</h3>
      <p className="experience-muted">Your pick{round.partner_reaction ? " · " + partner + " reacted: " + musicReactions[round.partner_reaction] : ""}</p>
      {round.yours ? <><TrackDisplay track={round.yours} />{playlists && <button className="interaction-button"
        onClick={() => setPick({ number: round.number, side: "you" })}>Add my pick to playlist</button>}</> : <p>Skipped</p>}
      <p className="experience-muted">{partner}’s pick</p>
      {round.partner ? <>
        <TrackDisplay track={round.partner} />
        <div className="experience-actions">
          {(Object.keys(musicReactions) as Reaction[]).map(value => <button key={value} className="interaction-button" disabled={busy}
            aria-pressed={round.your_reaction === value} onClick={() => act("react_music", {
              round: round.number, value: round.your_reaction === value ? null : value,
            })}>{musicReactions[value]}</button>)}
          {playlists && <button className="interaction-button" onClick={() => setPick({ number: round.number, side: "partner" })}>Add their pick to playlist</button>}
        </div>
      </> : <p>Skipped</p>}
    </section>)}
    {!!game.aux_rounds?.length && <div className="experience-actions">
      <button className="interaction-button" disabled={shared || share.isPending} onClick={() => {
        clientId.current ??= crypto.randomUUID();
        share.mutate({ path: "/api/v1/matches/" + match + "/messages", method: "POST",
          body: { content: "Shared music", client_id: clientId.current, music: { aux_id: game.id } } }, { onSuccess: () => setShared(true) });
      }}>{shared ? "Picks shared in chat" : "Share revealed picks"}</button>
      <Link className="interaction-button" to={"/chat/" + match} state={{ engagementDraft: "What made you pick your song?" }}>Discuss a pick</Link>
    </div>}
    {share.error && <p role="alert" className="experience-error">{share.error.message}</p>}
    {playlists && pick && <AddTrackDialog match={match} source={{ aux: { game_id: game.id, round: pick.number, side: pick.side } }} close={() => setPick(undefined)} />}
  </div>;
}

export function PlanFollowUp({ game, match, busy, act }: { game: GameDetail; match: number; busy: boolean; act: GameAction }) {
  const { date_reflections } = useFeatures();
  const [cancel, setCancel] = useState(false);
  const [reflection, setReflection] = useState(false);
  const plan = game.plan;
  if (!plan) return null;
  const agreed = plan.state === "agreed" || plan.state === "completed";
  const cancellable = ["proposed", "awaiting confirmation", "agreed"].includes(plan.state);
  return <div className="game-stack">
    {plan.state === "completed" && <p role="status">Both confirmed the activity took place.</p>}
    {agreed && <p className="experience-muted">Each person can confirm separately whether the activity took place.</p>}
    <div className="experience-actions">
      {plan.state === "awaiting confirmation" && plan.confirmations.you &&
        <button className="interaction-button" disabled={busy} onClick={() => act("withdraw_confirmation")}>Withdraw confirmation</button>}
      {plan.state === "agreed" && <button className="interaction-button" disabled={busy || plan.confirmed_occurrence}
        onClick={() => act("confirm_occurrence")}>{plan.confirmed_occurrence ? "You confirmed it took place" : "Confirm activity took place"}</button>}
      {date_reflections && agreed && <button className="interaction-button" onClick={() => setReflection(true)}>Private reflection</button>}
      {cancellable && <button className="interaction-button" onClick={() => setCancel(true)}>Cancel date plan</button>}
    </div>
    {cancel && cancellable && <div className="experience-card">
      <p>Cancel this plan for both participants?</p>
      <div className="experience-actions">
        <button className="interaction-button" onClick={() => setCancel(false)}>Keep plan</button>
        <button className="interaction-button primary" disabled={busy} onClick={() => { setCancel(false); act("cancel_plan"); }}>Confirm cancellation</button>
      </div>
    </div>}
    {date_reflections && reflection && agreed && <ReflectionDialog match={match} game={game.id} close={() => setReflection(false)} />}
  </div>;
}

function RouletteForm({ game, act, busy, editing, close }: {
  game: GameDetail; act: GameAction; busy: boolean; editing: boolean; close: () => void;
}) {
  const [choices, setChoices] = useState<RouletteChoices>(game.roulette_choices ?? {});
  function change(key: string, options: string[], strict: boolean) {
    const next = { ...choices };
    if (options.length) next[key] = { options, strict };
    else delete next[key];
    setChoices(next);
  }
  return <form className="experience-fields" onSubmit={event => { event.preventDefault(); act(editing ? "refine" : "submit", { choices }); }}>
    <p className="experience-muted">Leave any preference open. Mark a choice as firm when a plan must meet it.</p>
    {game.menus?.map(menu => <fieldset key={menu.id} className="experience-fields experience-list-fields">
      <legend>{menu.label}</legend>
      {menu.multiple ? <div className="experience-actions">{menu.options.map(value => {
        const current = choices[menu.id]?.options ?? [];
        const selected = current.includes(value);
        return <button type="button" className="interaction-button" key={value} aria-pressed={selected}
          disabled={!selected && current.length >= 4} onClick={() => change(menu.id,
            selected ? current.filter(option => option !== value) : [...current, value], choices[menu.id]?.strict ?? false)}>{value}</button>;
      })}</div> : <select aria-label={menu.label} value={choices[menu.id]?.options[0] ?? ""} onChange={event =>
        change(menu.id, event.target.value ? [event.target.value] : [], choices[menu.id]?.strict ?? false)}>
        <option value="">Flexible</option>{menu.options.map(value => <option key={value}>{value}</option>)}
      </select>}
      <label className="experience-check"><input type="checkbox" checked={choices[menu.id]?.strict ?? false}
        disabled={!choices[menu.id]} aria-label={"Firm preference for " + menu.label.toLowerCase()} onChange={event =>
          change(menu.id, choices[menu.id].options, event.target.checked)} /> Firm preference</label>
    </fieldset>)}
    <div className="experience-actions">
      <button className="interaction-button primary" disabled={busy}>{editing ? "Update preferences" : "Submit date preferences"}</button>
      {editing && <button type="button" className="interaction-button" onClick={close}>Back to idea</button>}
    </div>
  </form>;
}

export function RouletteRound({ game, act, busy, match }: { game: GameDetail; act: GameAction; busy: boolean; match: number }) {
  const [editing, setEditing] = useState<number>();
  const [windowChoice, setWindowChoice] = useState("");
  const bookmark = useExperienceAction();
  const plan = game.plan;
  if (game.status === "ready") return <Waiting>Both preferences are ready. Generate an idea you can review together.</Waiting>;
  if (!plan) return game.your_turn ? <RouletteForm game={game} act={act} busy={busy} editing={false} close={() => {}} />
    : <Waiting>Your choices are saved. Wait until both participants are ready.</Waiting>;
  if (plan.state === "cancelled") return <Waiting>This date plan was cancelled.</Waiting>;
  if (editing === plan.revision) {
    if (plan.bucket_id) return <form className="experience-fields" onSubmit={event => {
      event.preventDefault();
      setEditing(undefined);
      act("refine", { window: windowChoice || null });
    }}>
      <label>General time window<select value={windowChoice} onChange={event => setWindowChoice(event.target.value)}>
        <option value="">Decide together</option>
        {game.menus?.find(menu => menu.id === "window")?.options.map(value => <option key={value}>{value}</option>)}
      </select></label>
      <p className="experience-muted">Both participants review a new revision when the time window changes.</p>
      <div className="experience-actions">
        <button className="interaction-button primary" disabled={busy || windowChoice === (plan.window ?? "")}>Update time window</button>
        <button type="button" className="interaction-button" onClick={() => setEditing(undefined)}>Back to proposal</button>
      </div>
    </form>;
    return <RouletteForm game={game} act={act} busy={busy} editing close={() => setEditing(undefined)} />;
  }
  const idea = plan.idea;
  const bookmarkPath = idea?.id && "/api/v1/discovery/date-ideas/" + idea.id + "/bookmark";
  const savedIdea = bookmark.isSuccess && bookmark.variables?.path === bookmarkPath;
  const proposed = plan.state === "proposed" || plan.state === "awaiting confirmation";
  const agreed = plan.state === "agreed" || plan.state === "completed";
  return <div className="game-stack">
    <section className="experience-card">
      <p className="experience-muted">{plan.state === "agreed" ? "Plan agreed by both" : plan.state === "completed"
        ? "Activity completed" : proposed ? "Date proposal" : "Suggested idea"}</p>
      {idea ? <>
        <h3>{idea.title}</h3><p>{idea.description}</p>
        <div className="experience-tags">{[idea.budget, idea.minutes && "~" + idea.minutes + " minutes", plan.setting ?? idea.setting, plan.window, plan.food]
          .filter(Boolean).map(String).map(value => <span key={value}>{value}</span>)}</div>
        {idea.consideration && <p className="experience-muted">{idea.consideration}</p>}
      </> : <p role="status">{plan.empty_reason === "Suggestion set aside." ? plan.empty_reason
        : "No available idea meets both sets of firm preferences. You can adjust your own choices."}</p>}
      {proposed && <p className="experience-muted">Confirm when you agree to this revision. Agreement applies to this activity plan.</p>}
    </section>
    <div className="experience-actions">
      {plan.state === "suggested" && <>
        {idea && <button className="interaction-button primary" disabled={busy} onClick={() => act("propose")}>Propose this plan</button>}
        <button className="interaction-button" disabled={busy} onClick={() => act("reroll")}>Try another idea</button>
        {idea && <button className="interaction-button" disabled={busy} onClick={() => act("reject_idea")}>Set aside idea</button>}
      </>}
      {game.status === "active" && !plan.bucket_id &&
        <button className="interaction-button" disabled={busy} onClick={() => setEditing(plan.revision)}>Edit date preferences</button>}
      {game.status === "active" && proposed && plan.bucket_id &&
        <button className="interaction-button" disabled={busy} onClick={() => {
          setWindowChoice(plan.window ?? "");
          setEditing(plan.revision);
        }}>Change time window</button>}
      {bookmarkPath && <button className="interaction-button" disabled={bookmark.isPending || savedIdea} onClick={() =>
        bookmark.mutate({ path: bookmarkPath, method: "PUT", body: { saved: true } })}>
        {savedIdea ? "Idea saved" : "Save idea"}</button>}
      {idea && <Link className="interaction-button" to={"/chat/" + match}
        state={{ engagementDraft: "Would you like to talk about " + idea.title.toLowerCase() + "?" }}>Discuss in chat</Link>}
      {proposed && <button className="interaction-button primary" disabled={busy || plan.confirmations.you}
        onClick={() => act("confirm")}>{plan.confirmations.you ? "Waiting for your match" : "Confirm this plan"}</button>}
      {agreed && <>
        <button className="interaction-button" disabled={busy || plan.saved} onClick={() => act("save")}>{plan.saved ? "Plan saved" : "Save plan"}</button>
        <button className="interaction-button" disabled={busy || !!game.shared_at} onClick={() => act("share")}>
          {game.shared_at ? "Shared in chat" : "Share plan in chat"}</button>
      </>}
    </div>
    {bookmark.error && <p role="alert" className="experience-error">{bookmark.error.message}</p>}
    <PlanFollowUp game={game} match={match} busy={busy} act={act} />
  </div>;
}
