import { useEffect, useRef, useState, type ReactNode } from "react";
import { Check, Lightbulb } from "lucide-react";
import type { GameAction, GameAnswer, GameDetail, Question, SurveyResult, TurnResult } from "./gameTypes";

export function GameOptions({ label, options, selected, disabled, select }: {
  label: string; options: string[]; selected: number | null; disabled: boolean; select: (index: number) => void;
}) {
  return <fieldset className="game-options">
    <legend className="sr-only">{label}</legend>
    {options.map((option, index) =>
      <button key={option} type="button" className="game-choice" aria-pressed={selected === index}
        disabled={disabled} onClick={() => select(index)}>
        <span>{option}</span>{selected === index && <Check aria-hidden="true" size={18} />}
      </button>)}
  </fieldset>;
}

export function Waiting({ children }: { children: ReactNode }) {
  return <p className="game-waiting" role="status">{children}</p>;
}

function answerLabel(value: GameAnswer, question: Question) {
  return value === null ? "Skipped" : typeof value === "number" ? question.options[value] : value;
}

function SurveyResults({ result, partner }: { result: SurveyResult; partner: string }) {
  return <div className="game-stack" data-testid="game-reveal">
    <p className="game-result-lead">
      {result.compared ? `You agreed on ${result.shared} of ${result.compared} questions you both answered.`
        : "You finished the round. There were no answers to compare."}
    </p>
    {result.starter && <p className="game-starter"><Lightbulb size={17} aria-hidden="true" />{result.starter}</p>}
    <ol className="game-results">
      {result.questions.map(({ question, mine, other, shared, skipped }) => <li key={question.id}>
        <small>{skipped ? "Skipped" : shared ? "Shared choice" : "Different answers"}</small>
        <strong>{question.options.length && question.prompt === "Which would you rather choose?"
          ? question.options.join(" or ") + "?" : question.prompt}</strong>
        <dl><div><dt>You</dt><dd>{answerLabel(mine, question)}</dd></div>
          <div><dt>{partner}</dt><dd>{answerLabel(other, question)}</dd></div></dl>
      </li>)}
    </ol>
  </div>;
}

function SurveyQuestion({ question, index, total, busy, act }: {
  question: Question; index: number; total: number; busy: boolean; act: GameAction;
}) {
  const [choice, setChoice] = useState<number | null>(null);
  const [text, setText] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, []);
  return <section className="game-round game-stack">
    <div className="game-progress">
      <span>Question {index + 1} of {total}</span><span>{question.category}</span>
      <progress aria-label="Questions answered" value={index} max={total} />
    </div>
    <h3 ref={heading} tabIndex={-1}>{question.prompt}</h3>
    <form className="game-stack" onSubmit={event => {
      event.preventDefault();
      act("submit", { question_id: question.id, value: question.options.length ? choice : text.trim() });
    }}>
      {question.options.length > 0
        ? <GameOptions label="Answer choices" options={question.options} selected={choice} select={setChoice} disabled={busy} />
        : <label>Your answer
          <textarea value={text} maxLength={160} rows={2} disabled={busy} onChange={event => setText(event.target.value)} />
        </label>}
      <div className="game-actions">
        <button type="submit" className="interaction-button primary"
          disabled={busy || (question.options.length ? choice === null : !text.trim())}>Save answer</button>
        <button type="button" className="interaction-button" disabled={busy}
          onClick={() => act("submit", { question_id: question.id, value: null })}>Skip question</button>
      </div>
    </form>
  </section>;
}

export function SurveyRound({ game, busy, act, partner }: {
  game: GameDetail; busy: boolean; act: GameAction; partner: string;
}) {
  if (game.result) return <SurveyResults result={game.result} partner={partner} />;
  if (game.status === "ready") return <Waiting>You both finished. Reveal when you're ready.</Waiting>;
  const answers = game.your_answers ?? {};
  const question = game.questions?.find(item => !Object.hasOwn(answers, item.id));
  if (!question) return <Waiting>Your answers are saved. You'll see each other's answers when you both finish.</Waiting>;
  return <SurveyQuestion key={question.id} question={question} index={Object.keys(answers).length}
    total={game.round_count} busy={busy} act={act} />;
}

function TruthsAuthor({ busy, act }: { busy: boolean; act: GameAction }) {
  const [statements, setStatements] = useState(["", "", ""]);
  const [lie, setLie] = useState<number | null>(null);
  const [explanation, setExplanation] = useState("");
  return <form className="game-stack" onSubmit={event => {
    event.preventDefault();
    act("submit", { statements, lie, explanation });
  }}>
    <p>Write two true statements and one you made up. Select the invented one below.</p>
    <details><summary>Writing ideas</summary>
      <p>Try a hobby you picked up, a snack you always order, or an unlikely thing you did during a college break.</p>
    </details>
    {statements.map((statement, index) => <label key={index}>Statement {index + 1}
      <input required maxLength={160} value={statement} disabled={busy}
        onChange={event => setStatements(current => current.map((value, position) => position === index ? event.target.value : value))} />
    </label>)}
    <label>Which statement is invented?
      <select value={lie ?? ""} disabled={busy} onChange={event => setLie(event.target.value ? Number(event.target.value) : null)}>
        <option value="">Choose a statement</option>
        {statements.map((_, index) => <option key={index} value={index}>Statement {index + 1}</option>)}
      </select>
    </label>
    <label>Explanation (optional)
      <textarea rows={2} maxLength={240} value={explanation} disabled={busy} onChange={event => setExplanation(event.target.value)} />
    </label>
    <button className="interaction-button primary"
      disabled={busy || statements.some(statement => !statement.trim()) || lie === null}>Send statements</button>
  </form>;
}

function FavouriteAuthor({ game, busy, act }: { game: GameDetail; busy: boolean; act: GameAction }) {
  const [category, setCategory] = useState("");
  const [answer, setAnswer] = useState("");
  const [custom, setCustom] = useState(false);
  const menu = game.menus?.find(item => item.id === category);
  const customAnswer = custom || !menu?.options.length;
  return <form className="game-stack" onSubmit={event => {
    event.preventDefault();
    act("submit", { category, label: answer.trim(), custom: customAnswer });
  }}>
    <p>Pick a favourite. The other player sees the category and, for a listed answer, the full set of choices.</p>
    <label>Category
      <select value={category} disabled={busy} onChange={event => { setCategory(event.target.value); setAnswer(""); setCustom(false); }}>
        <option value="">Choose a category</option>
        {game.menus?.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
      </select>
    </label>
    {menu && <>
      {menu.options.length > 0 && <label className="game-check"><input type="checkbox" checked={custom} disabled={busy}
        onChange={event => { setCustom(event.target.checked); setAnswer(""); }} /> Use my own answer</label>}
      <label>Your favourite
        {customAnswer ? <input maxLength={100} value={answer} disabled={busy} onChange={event => setAnswer(event.target.value)} />
          : <select value={answer} disabled={busy} onChange={event => setAnswer(event.target.value)}>
            <option value="">Choose a favourite</option>
            {menu.options.map(option => <option key={option} value={option}>{option}</option>)}
          </select>}
      </label>
    </>}
    <button className="interaction-button primary" disabled={busy || !category || !answer.trim()}>Save favourite</button>
  </form>;
}

function Guess({ game, busy, act }: { game: GameDetail; busy: boolean; act: GameAction }) {
  const [choice, setChoice] = useState<number | null>(null);
  const [guess, setGuess] = useState("");
  const menu = game.menus?.find(item => item.id === game.visible_prompt?.category);
  const options = game.visible_prompt?.statements ?? (game.visible_prompt?.custom ? [] : menu?.options ?? []);
  return <form className="game-stack" onSubmit={event => {
    event.preventDefault();
    if (options.length && choice === null) return;
    act("submit", { guess: game.kind === "truths" ? choice : options[choice ?? -1] ?? guess.trim() });
  }}>
    <p>{game.kind === "truths" ? "Which statement do you think was invented?" : `Guess their favourite in ${menu?.label ?? "this category"}.`}</p>
    {options.length > 0
      ? <GameOptions label="Guess choices" options={options} selected={choice} select={setChoice} disabled={busy} />
      : <label>Your guess<input maxLength={100} value={guess} disabled={busy} onChange={event => setGuess(event.target.value)} /></label>}
    <button className="interaction-button primary" disabled={busy || (options.length ? choice === null : !guess.trim())}>Submit guess</button>
  </form>;
}

function RoundResult({ round, partner }: { round: TurnResult; partner: string }) {
  const { answer, guess } = round;
  const author = round.you_authored ? "You" : partner;
  return <li>
    <small>Round {round.round} · {author} wrote the answer</small>
    {answer.statements ? <>
      <strong>{guess === answer.lie ? "The lie was guessed." : "The lie went undetected."}</strong>
      <ul>{answer.statements.map((statement, index) => <li key={statement}>
        {statement} {index === answer.lie && <span className="game-marker">Invented</span>}
        {index === guess && <span className="game-marker">Guessed</span>}
      </li>)}</ul>
      {answer.explanation && <p>{answer.explanation}</p>}
    </> : <>
      <strong>{round.judgement === "correct" ? "Correct guess" : round.judgement === "close" ? "Close guess" : "Different guesses"}</strong>
      <dl><div><dt>Favourite</dt><dd>{answer.label}</dd></div><div><dt>Guess</dt><dd>{guess}</dd></div></dl>
    </>}
  </li>;
}

export function TurnRounds({ game, busy, act, partner }: { game: GameDetail; busy: boolean; act: GameAction; partner: string }) {
  return <div className="game-stack">
    {game.status !== "completed" && <section className="game-round game-stack">
      <div className="game-progress">
        <span>Round {game.round} of {game.round_count}</span>
        <span>{game.you_author ? "You are the author" : `${partner} is the author`}</span>
        <progress aria-label="Rounds completed" value={game.round - 1} max={game.round_count} />
      </div>
      {game.status === "ready" ? <Waiting>The guess is in. Ready for the reveal?</Waiting>
        : !game.your_turn ? <Waiting>Waiting for the other player to take their turn.</Waiting>
        : game.phase === "answer" ? (game.kind === "truths" ? <TruthsAuthor key={game.round} busy={busy} act={act} />
          : <FavouriteAuthor key={game.round} game={game} busy={busy} act={act} />)
        : game.phase === "guess" ? <Guess key={game.round} game={game} busy={busy} act={act} />
        : <div className="game-stack">
          <p>Their guess was <strong>{game.guess_for_review}</strong>. How close was it?</p>
          <div className="game-actions">{(["correct", "close", "different"] as const).map(judgement =>
            <button key={judgement} className="interaction-button" disabled={busy} onClick={() => act("submit", { judgement })}>
              {judgement === "correct" ? "Correct" : judgement === "close" ? "Close" : "Different"}
            </button>)}</div>
        </div>}
    </section>}
    {!!game.rounds?.length && <ol className="game-results" aria-label="Revealed rounds">
      {[...game.rounds].reverse().map(round => <RoundResult key={round.round} round={round} partner={partner} />)}
    </ol>}
    {game.status === "completed" && <p className="game-starter"><Lightbulb size={17} aria-hidden="true" />
      {game.kind === "truths" ? "Which true statement has a story worth sharing?" : "What got you into your favourite?"}</p>}
  </div>;
}
