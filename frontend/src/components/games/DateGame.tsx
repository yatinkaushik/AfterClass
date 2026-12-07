import { useState } from "react";
import type { DateChoices, GameAction, GameDetail } from "./gameTypes";
import { Waiting } from "./GameRounds";
import { PlanFollowUp } from "./ExperienceRounds";

function DatePreferences({ game, busy, editing, act, onBack }: {
  game: GameDetail; busy: boolean; editing: boolean; act: GameAction; onBack: () => void;
}) {
  const [choices, setChoices] = useState<DateChoices>(game.your_choices ?? {});
  const update = (id: string, value: DateChoices[string]) => setChoices(current => ({ ...current, [id]: value }));
  return <form className="game-stack" onSubmit={event => { event.preventDefault(); act(editing ? "refine" : "submit", { choices }); }}>
    <p>{editing ? "Changing a preference asks both players to review the updated plan." : "Pick one option in each category. A firm preference must be met for you to agree on the plan."}</p>
    <div className="game-date-inputs">{game.menus?.map(menu => {
      const option = choices[menu.id]?.option ?? "";
      const flexibleOnly = !option || ["Flexible budget", "Either setting"].includes(option);
      return <fieldset className="game-date-field" key={menu.id}>
        <label>{menu.label}
          <select value={option} required disabled={busy} onChange={event => {
            const option = event.target.value;
            const flexible = ["Flexible budget", "Either setting"].includes(option);
            update(menu.id, { option, strict: !flexible && (choices[menu.id]?.strict ?? false) });
          }}>
            <option value="">Choose an option</option>
            {menu.options.map(value => <option key={value} value={value}>{value}</option>)}
          </select>
        </label>
        <label className="game-check"><input type="checkbox" checked={choices[menu.id]?.strict ?? false}
          aria-label={`Firm preference for ${menu.label.toLowerCase()}`}
          disabled={busy || flexibleOnly} onChange={event => update(menu.id, { option, strict: event.target.checked })} /> Firm preference</label>
      </fieldset>;
    })}</div>
    <div className="game-actions">
      <button className="interaction-button primary" disabled={busy || game.menus?.some(menu => !choices[menu.id]?.option)}>
        {editing ? "Update suggestion" : "Lock in preferences"}
      </button>
      {editing && <button type="button" className="interaction-button" disabled={busy} onClick={onBack}>Back to suggestion</button>}
    </div>
  </form>;
}

export function DateGame({ game, busy, act, partner, match }: { game: GameDetail; busy: boolean; act: GameAction; partner: string; match?: number }) {
  const [editingRevision, setEditingRevision] = useState<number>();
  const [finish, setFinish] = useState(false);
  const plan = game.plan;
  if (game.status === "ready") return <Waiting>You both picked your preferences. Reveal the suggestions together.</Waiting>;
  if (!plan) return game.your_turn
    ? <DatePreferences game={game} busy={busy} act={act} editing={false} onBack={() => {}} />
    : <Waiting>Your preferences are saved. You can compare them when both players finish.</Waiting>;
  if (plan.state === "cancelled") return <Waiting>This date plan was cancelled.</Waiting>;
  if (editingRevision === plan.revision && game.status === "active") {
    return <DatePreferences key={plan.revision} game={game} busy={busy} act={act} editing onBack={() => setEditingRevision(undefined)} />;
  }
  const hasConflicts = plan.categories.some(category => category.suggested === null);
  const agreed = plan.confirmations.you && plan.confirmations.partner;
  const completed = game.status === "completed";
  return <div className="game-stack" data-testid="date-plan">
    <h3>{agreed ? "Plan agreed by both" : completed ? "Shared preferences" : "Your game suggestion"}</h3>
    <p>{agreed ? "You can use this plan to keep talking about where and when to meet."
      : completed ? "You finished the game without agreeing on a plan."
      : "Review each choice together. Both players can confirm once the suggestion suits them."}</p>
    {hasConflicts && <p className="game-waiting" role="status">Some firm preferences conflict. You can keep them and finish, or choose new preferences together.</p>}
    <ol className="game-results game-date-results">
      {plan.categories.map(category => <li key={category.id}>
        <small>{category.label}</small>
        <strong>{category.suggested ?? "Needs discussion"}</strong>
        <dl>
          <div><dt>You</dt><dd>{game.your_choices?.[category.id]?.option}{game.your_choices?.[category.id]?.strict && " (firm)"}</dd></div>
          <div><dt>{partner}</dt><dd>{game.partner_choices?.[category.id]?.option}{game.partner_choices?.[category.id]?.strict && " (firm)"}</dd></div>
        </dl>
        {category.alternatives.length > 1 && <p>Also works for both: {category.alternatives.slice(1).join(", ")}</p>}
        {!category.suggested && <p>Discuss which option you can each choose or make flexible.</p>}
      </li>)}
    </ol>
    {completed && agreed && <div className="game-actions">
      <button className="interaction-button" disabled={busy || plan.saved} onClick={() => act("save")}>
        {plan.saved ? "Saved to game history" : "Save plan"}
      </button>
      <button className="interaction-button primary" disabled={busy || !!game.shared_at} onClick={() => act("share")}>
        {game.shared_at ? "Shared in chat" : "Share plan in chat"}
      </button>
    </div>}
    {!completed && <>
      {plan.confirmations.you && <Waiting>You confirmed this suggestion. Waiting for {partner} to review it.</Waiting>}
      {plan.confirmations.partner && <Waiting>{partner} confirmed this suggestion.</Waiting>}
      <div className="game-actions">
        <button className="interaction-button primary" disabled={busy || hasConflicts || plan.confirmations.you}
          onClick={() => act("confirm")}>Confirm this plan</button>
        <button className="interaction-button" disabled={busy} onClick={() => setEditingRevision(plan.revision)}>Refine preferences</button>
        <button className="interaction-button" disabled={busy} onClick={() => setFinish(!finish)}>Finish without a plan</button>
      </div>
      {finish && <div className="game-stack">
        <p>Both players will be able to revisit the preferences in game history.</p>
        <button className="interaction-button" disabled={busy} onClick={() => act("finish")}>Confirm finish without a plan</button>
      </div>}
    </>}
    {match && <PlanFollowUp game={game} match={match} busy={busy} act={act} />}
  </div>;
}
