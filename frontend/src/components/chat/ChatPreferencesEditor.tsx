import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { InteractionDialog } from "@/components/InteractionDialog";
import { apiFetch } from "@/lib/api";
import type { ChatPreferences, OpeningCategory, OpeningMove } from "@/types/api";

const endpoint = "/api/v1/matches/preferences";
const categories: Record<OpeningCategory, { label: string; questions: string[] }> = {
  funny: { label: "Funny", questions: ["What's your most irrational fear?", "What's the worst joke you still tell?"] },
  personality: { label: "Personality", questions: ["What's something you're currently obsessed with?", "What's something you could talk about for hours?"] },
  music: { label: "Music", questions: ["What's a song you never skip?", "Which album would you give to a friend?"] },
  college: { label: "College life", questions: ["What's your funniest college memory?", "What's your favourite study break?"] },
  dating: { label: "Dating", questions: ["What's your ideal first date?", "What's a small gesture that means a lot to you?"] },
  hypothetical: { label: "Hypothetical", questions: ["If you could start a campus club tomorrow, what would it be?", "What would you do with an extra hour every day?"] },
  deep: { label: "Deep conversations", questions: ["What belief have you changed your mind about?", "When do you feel most like yourself?"] },
  food: { label: "Food", questions: ["What's your most controversial food opinion?", "What's the meal that reminds you of home?"] },
  travel: { label: "Travel", questions: ["What's the best day trip you've ever taken?", "Which place would you revisit and why?"] },
};

export function ChatPreferencesEditor({ onClose }: { onClose: () => void }) {
  const query = useQuery({ queryKey: ["chat-preferences"], queryFn: () => apiFetch<ChatPreferences>(endpoint) });
  return <InteractionDialog title="Opening Moves and Match Note" onClose={onClose}>
    {query.isPending && <p role="status">Loading your preferences…</p>}
    {query.isError && <p role="alert">Couldn’t load your preferences. <button className="interaction-button" onClick={() => void query.refetch()}>Try again</button></p>}
    {query.data && <PreferenceForm initial={query.data} onClose={onClose} />}
  </InteractionDialog>;
}

function PreferenceForm({ initial, onClose }: { initial: ChatPreferences; onClose: () => void }) {
  const client = useQueryClient();
  const [rows, setRows] = useState(initial.opening_moves);
  const [note, setNote] = useState(initial.match_note ?? "");
  const save = useMutation({
    mutationFn: () => apiFetch<ChatPreferences>(endpoint, {
      method: "PUT", body: JSON.stringify({ opening_moves: rows, match_note: note }),
    }),
    onSuccess: (value) => {
      client.setQueryData(["chat-preferences"], value);
      void client.invalidateQueries({ queryKey: ["chat-context"] });
      onClose();
    },
  });
  function update(index: number, value: Partial<OpeningMove>) {
    setRows((current) => current.map((row, i) => i === index ? { ...row, ...value } : row));
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }
  return <form className="chat-preference-form" onSubmit={submit}>
    <p>Only romantic matches can see these. Set up to three questions or leave them blank.</p>
    {rows.map((row, index) => <fieldset key={row.id}>
      <legend>Opening question {index + 1}</legend>
      <label>Category <select value={row.category}
        onChange={(event) => update(index, { category: event.currentTarget.value as OpeningCategory })}>
        {Object.entries(categories).map(([value, category]) => <option key={value} value={value}>{category.label}</option>)}
      </select></label>
      <div className="chat-pills">{categories[row.category].questions.map((question) =>
        <button type="button" className="interaction-button" key={question} onClick={() => update(index, { question })}>
          {question}
        </button>)}</div>
      <label>Question <input value={row.question} maxLength={180} minLength={5} required
        onChange={(event) => update(index, { question: event.currentTarget.value })} /></label>
      <button type="button" className="interaction-button"
        onClick={() => setRows((current) => current.filter((_, i) => i !== index))}>Remove question</button>
    </fieldset>)}
    {rows.length < 3 && <button className="interaction-button" type="button" onClick={() =>
      setRows([...rows, { id: crypto.randomUUID(), category: "personality", question: "" }])}>Add opening question</button>}
    <label>Match Note <textarea value={note} maxLength={280} rows={3}
      placeholder="Anything a new match should know about chatting with you?"
      onChange={(event) => setNote(event.currentTarget.value)} /></label>
    {save.error && <p role="alert">{save.error.message}</p>}
    <button className="interaction-button primary" disabled={save.isPending}>Save conversation preferences</button>
  </form>;
}
