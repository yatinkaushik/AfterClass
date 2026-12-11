import { useState, type FormEvent } from "react";
import { CalendarHeart, Sparkles } from "lucide-react";
import { InteractionDialog } from "@/components/InteractionDialog";
import { ActionError, Confirm } from "./PairProfiles";
import { useDoubleDateAction, type Activities, type Answer, type Group, type Plan, type Preference, type Vibe } from "./data";

const labels: Record<string, string> = { activity: "Activity", food: "Food", budget: "Budget per person",
  window: "General time window", setting: "Setting", duration: "Duration" };

export function PlanPreview({ plan }: { plan: Plan }) {
  return <div className="dd-stack">
    <p>{plan.status === "agreed" ? "All four approved these details. Use the chat to arrange any meeting." : "Review the suggestion and confirm when it works for you."}</p>
    {plan.proposal && <dl className="dd-details">
      {Object.entries(plan.proposal.categories).map(([key, option]) => <div key={key}>
        <dt>{labels[key]}</dt><dd>{option.suggestion ?? "Firm preferences conflict"}</dd>
      </div>)}
      {plan.proposal.venue && <div><dt>Suggested public venue</dt><dd>{plan.proposal.venue}</dd></div>}
    </dl>}
  </div>;
}

function VibeRound({ vibe, group, base }: { vibe: Vibe; group: Group; base: string }) {
  const action = useDoubleDateAction();
  const [choices, setChoices] = useState<(Answer | undefined)[]>(Array(5).fill(undefined));
  const [cancel, setCancel] = useState(false);
  const uri = `${base}/vibes/${vibe.id}`;
  return <div className="dd-stack">
    {vibe.results ? <div className="dd-stack" data-testid="dd-vibe-reveal">
      <h3>All four finished</h3>
      <ol className="dd-survey">{vibe.questions.map((question, index) => {
        const summary = vibe.results!.summary[index];
        return <li key={question.id}>
          <strong>{question.prompt}</strong>
          <p>{question.options.map((value, choice) => `${summary.counts[choice]} chose ${value}`).join(" · ")}
            {summary.skipped ? ` · ${summary.skipped} skipped` : ""}</p>
          <dl className="dd-details">{vibe.results!.participants.map(person => <div key={person.id}>
            <dt>{group.participants.find(p => p.id === person.id)?.name}</dt>
            <dd>{person.answers[index] === null ? "Skipped" : question.options[person.answers[index]!]}</dd>
          </div>)}</dl>
        </li>;
      })}</ol>
      <button className="interaction-button primary dd-start" disabled={action.isPending}
        onClick={() => action.mutate({ at: base + "/vibes" })}>Start another round</button>
    </div> : <>
      <p>Choices stay private until all four people submit or skip each question.</p>
      {vibe.answered ? <p role="status" className="dd-note">Your choices are saved. The reveal appears when everyone finishes.</p> :
        <form className="dd-stack" onSubmit={event => {
          event.preventDefault();
          if (!choices.includes(undefined)) action.mutate({ at: uri, method: "PUT", body: { answers: choices } });
        }}>
          <div className="dd-survey">
            {vibe.questions.map((question, index) => <fieldset className="dd-checks" key={question.id}>
              <legend>{question.prompt}</legend>
              {[...question.options, "Skip"].map((choice, i) => <label key={choice}>
                <input type="radio" name={`vibe-${question.id}`} checked={choices[index] === (i === 2 ? null : i)}
                  onChange={() => setChoices(values => values.map((value, position) => index === position ? (i === 2 ? null : i) : value))} />
                {choice}
              </label>)}
            </fieldset>)}
          </div>
          <div className="dd-sticky-actions"><button className="interaction-button primary" disabled={action.isPending || choices.includes(undefined)}>
            Send choices
          </button></div>
        </form>}
      <small className="dd-muted">Round open until {new Date(vibe.expires_at).toLocaleDateString([], { dateStyle: "medium" })}</small>
      <button className="interaction-button dd-start" onClick={() => setCancel(true)}>Cancel Vibe Check</button>
      {cancel && <Confirm title="Cancel this round?" onClose={() => setCancel(false)} busy={action.isPending}
        run={() => action.mutate({ at: uri, method: "DELETE" }, { onSuccess: () => setCancel(false) })}>
        <p>The round and its submitted choices will be removed for everyone.</p><ActionError error={action.error} />
      </Confirm>}
    </>}
    <ActionError error={action.error} />
  </div>;
}

function DatePreferenceForm({ plan, menu, onSubmit, busy }: {
  plan: Plan; menu: Activities["menus"]; onSubmit: (values: Record<string, Preference>) => void; busy: boolean;
}) {
  const [values, setValues] = useState<Record<string, Preference>>(plan.your_choices ?? {});
  return <form className="dd-stack dd-form" onSubmit={event => { event.preventDefault(); onSubmit(values); }}>
    <p>Pick one option per category. Mark an option firm when it must be part of the plan.</p>
    <div className="dd-two-column">{Object.entries(menu).map(([key, options]) => <fieldset className="dd-checks" key={key}>
      <legend>{labels[key]}</legend>
      <label className="sr-only" htmlFor={`pref-${key}`}>{labels[key]}</label>
      <select id={`pref-${key}`} value={values[key]?.option ?? ""} required onChange={e => setValues({
        ...values, [key]: { option: e.target.value, strict: e.target.value !== "Flexible" && (values[key]?.strict ?? false) },
      })}>
        <option value="">Choose an option</option>
        {options.map(option => <option key={option}>{option}</option>)}
      </select>
      <label><input type="checkbox" aria-label={`Firm preference for ${labels[key].toLowerCase()}`}
        checked={values[key]?.strict ?? false} disabled={!values[key]?.option || values[key].option === "Flexible"}
        onChange={e => setValues({ ...values, [key]: { ...values[key], strict: e.target.checked } })} /> Firm preference</label>
    </fieldset>)}</div>
    <button className="interaction-button primary dd-start" disabled={busy || Object.keys(menu).some(key => !values[key]?.option)}>
      Save my preferences
    </button>
  </form>;
}

function DateRevisionForm({ plan, onSubmit, onCancel, busy }: {
  plan: Plan; onSubmit: (choices: Record<string, string>, venue: string, publicVenue: boolean) => void;
  onCancel: () => void; busy: boolean;
}) {
  const categories = plan.proposal!.categories;
  const [choices, setChoices] = useState(Object.fromEntries(
    Object.entries(categories).map(([key, value]) => [key, value.suggestion ?? ""])));
  const [venue, setVenue] = useState(plan.proposal?.venue ?? "");
  const [publicVenue, setPublicVenue] = useState(false);
  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(choices, venue, publicVenue);
  }
  return <form className="dd-stack dd-form" onSubmit={submit}>
    <p>Choose options that fit everyone’s firm preferences. A new suggestion asks all four people to review it again.</p>
    <div className="dd-two-column">{Object.entries(categories).map(([key, option]) => <label key={key}>{labels[key]}
      <select value={choices[key]} required onChange={e => setChoices({ ...choices, [key]: e.target.value })}>
        {option.alternatives.map(value => <option key={value}>{value}</option>)}
      </select></label>)}</div>
    <label>Public venue (optional)<input value={venue} maxLength={100} onChange={e => { setVenue(e.target.value); setPublicVenue(false); }} /></label>
    {!!venue.trim() && <label className="dd-check-label"><input type="checkbox" checked={publicVenue}
      onChange={e => setPublicVenue(e.target.checked)} /> This is a public meeting place</label>}
    <div className="dd-actions">
      <button className="interaction-button primary" disabled={busy || !!venue.trim() && !publicVenue}>Share revised suggestion</button>
      <button className="interaction-button" type="button" onClick={onCancel}>Go back</button>
    </div>
  </form>;
}

function PlanActions({ plan, base, menus, current, onPlanChange }: {
  plan: Plan; base: string; menus: Activities["menus"]; current: boolean; onPlanChange?: () => void;
}) {
  const action = useDoubleDateAction();
  const [edit, setEdit] = useState<"preferences" | "review">();
  const [cancel, setCancel] = useState(false);
  const uri = `${base}/plans/${plan.id}`;
  const run = (verb: string, extra?: object) => action.mutate({
    at: uri + "/actions", body: { action: verb, version: plan.version, ...extra },
  }, { onSuccess: () => { setEdit(undefined); setCancel(false); onPlanChange?.(); } });
  const conflict = !!Object.values(plan.proposal?.categories ?? {}).some(value => value.firm_conflict);
  const busy = action.isPending;
  return <div className="dd-stack">
    <h3>{plan.status === "agreed" ? "Agreed plan" : plan.status === "proposed" ? "Group suggestion" : "Choose your preferences"}</h3>
    {plan.proposal && <PlanPreview plan={plan} />}
    {conflict && <p className="dd-note">Some firm preferences differ. You can keep them, or update your own choices to find an option that works for everyone.</p>}
    {plan.status === "collecting" && plan.your_choices && !edit
      ? <p role="status" className="dd-note">Your choices are saved. You’ll get a suggestion when all four people submit.</p> : null}
    {(edit === "preferences" || plan.status === "collecting" && !plan.your_choices) &&
      <DatePreferenceForm key={plan.version} plan={plan} menu={menus} busy={busy} onSubmit={choices => action.mutate({
        at: uri + "/preferences", method: "PUT", body: { choices, version: plan.version },
      }, { onSuccess: () => setEdit(undefined) })} />}
    {edit === "review" && plan.proposal && !conflict && <DateRevisionForm key={plan.version} plan={plan}
      busy={busy} onCancel={() => setEdit(undefined)}
      onSubmit={(choices, venue, public_venue) => run("revise", { choices, venue, public_venue })} />}
    {plan.approved_by_you && plan.status === "proposed" && <p role="status" className="dd-note">You approved this revision. The plan will be agreed when all four approve.</p>}
    {!edit && <div className="dd-actions">
      {plan.status === "proposed" && plan.approved_by_you && <button className="interaction-button" disabled={busy}
        onClick={() => run("withdraw")}>Withdraw my approval</button>}
      {plan.status === "proposed" && !plan.approved_by_you && <button className="interaction-button primary"
        disabled={busy || conflict} onClick={() => run("approve")}>Approve this plan</button>}
      {plan.status !== "agreed" && plan.your_choices && <button className="interaction-button"
        onClick={() => setEdit("preferences")}>Update my preferences</button>}
      {current && plan.proposal && !conflict && <button className="interaction-button"
        onClick={() => setEdit("review")}>Revise suggestion</button>}
      {plan.status === "agreed" && <><button className="interaction-button" disabled={busy || plan.saved}
        onClick={() => run("save")}>{plan.saved ? "Saved to group plans" : "Save plan"}</button>
        <button className="interaction-button primary" disabled={busy || !!plan.shared_at}
          onClick={() => run("share")}>{plan.shared_at ? "Shared in chat" : "Share in chat"}</button></>}
      <button className="interaction-button" disabled={busy} onClick={() => setCancel(true)}>Cancel plan</button>
    </div>}
    <ActionError error={action.error} />
    {cancel && <Confirm title="Cancel this date plan?" onClose={() => setCancel(false)} busy={busy} run={() => run("cancel")}>
      <p>The suggestion and any shared copy will be removed for everyone.</p><ActionError error={action.error} />
    </Confirm>}
  </div>;
}

import { useFeatures } from "@/lib/features";

export type ActivityTab = "starters" | "vibe" | "plans";

export function GroupActivities({ group, data, base, initial, onClose, useStarter }: {
  group: Group; data: Activities; base: string; initial: ActivityTab; onClose: () => void;
  useStarter: (starter: string) => void;
}) {
  const flags = useFeatures();
  const [selected, setTab] = useState(initial);
  const tab = selected === "vibe" && !flags.games || selected === "plans" && !flags.date_planning ? "starters" : selected;
  const action = useDoubleDateAction();
  return <InteractionDialog title="In this group" onClose={onClose} className="dd-dialog">
    <nav className="dd-tabs" aria-label="Group activities">
      {([["starters", "Icebreakers"], ["vibe", "Vibe Check"], ["plans", "Date plans"]] as const)
        .filter(([key]) => key === "starters" || (key === "vibe" ? flags.games : flags.date_planning))
        .map(([key, title]) => <button className="interaction-button" key={key} aria-pressed={tab === key}
          onClick={() => setTab(key)}>{title}</button>)}
    </nav>
    {tab === "starters" && <section className="dd-stack">
      <h3>Something to ask the group</h3>
      <p>Choose a prompt to edit in the composer.</p>
      {[...data.starters, ...data.icebreakers.filter(value => !data.starters.includes(value))].map(question =>
        <button className="dd-starter" key={question} onClick={() => useStarter(question)}>
          <Sparkles size={17} aria-hidden="true" /> {question}</button>)}
    </section>}
    {tab === "vibe" && <section className="dd-stack">
      <h3>Group Vibe Check</h3>
      {data.vibe ? <VibeRound key={data.vibe.id} vibe={data.vibe} group={group} base={base} /> :
        <><p>Five questions about what you enjoy doing together. Answer whenever you have time.</p>
          <button className="interaction-button primary dd-start" disabled={action.isPending}
            onClick={() => action.mutate({ at: base + "/vibes" })}><Sparkles size={18} aria-hidden="true" /> Start Vibe Check</button></>}
    </section>}
    {tab === "plans" && <section className="dd-stack">
      <h3>Plan a Double Date</h3>
      {data.plan && <PlanActions key={data.plan.id} plan={data.plan} base={base} menus={data.menus} current />}
      {(!data.plan || data.plan.status === "agreed") && <button className="interaction-button primary dd-start" disabled={action.isPending}
        onClick={() => action.mutate({ at: base + "/plans" })}><CalendarHeart size={18} aria-hidden="true" /> Start a date plan</button>}
      {data.saved.filter(plan => plan.id !== data.plan?.id).map(plan => <details className="dd-note" key={plan.id}>
        <summary>Saved plan · {plan.proposal?.categories.activity?.suggestion ?? "Outing"}</summary>
        <PlanActions plan={plan} base={base} menus={data.menus} current={false} />
      </details>)}
    </section>}
    <ActionError error={action.error} />
  </InteractionDialog>;
}
