import { useState } from "react";
import type { PromptItem } from "@/types/api";

const catalogue = {
  Personality: ["Dating me is like…", "My biggest green flag…", "Something I could talk about for hours…", "A small thing that makes my day…", "My friends would describe me as…"],
  Humour: ["The quickest way to make me laugh…", "My most irrational fear…", "A joke I tell too often…", "The fictional character I secretly relate to…", "A small inconvenience I take personally…"],
  Relationships: ["My love language is…", "A relationship habit I admire…", "I feel most appreciated when…", "A green flag I look for…", "A little tradition I'd like to start together…"],
  "Campus life": ["The best thing about college…", "My ideal AfterClass evening", "A small thing I love about campus", "My favourite campus shortcut…", "One campus event I never miss…"],
  Music: ["The song that explains my personality…", "An album I never skip…", "My go-to karaoke song…", "The gig I still talk about…", "The soundtrack to my walk home…"],
  Food: ["My most controversial food opinion…", "A snack I'd cross campus for…", "The dish I make for friends…", "My comfort food order…", "The only thing I'd queue an hour for…"],
  Travel: ["A place I'd revisit in a heartbeat…", "My ideal weekend trip…", "My favourite thing to do in a new city…", "The best thing I've discovered by getting lost…", "A place I'd like you to show me…"],
  Ambitions: ["A goal I'm working towards…", "A skill I'd love to learn…", "A project I'm proud of…", "My dream side project…", "A challenge I want to take on this year…"],
  Lifestyle: ["My ideal Sunday…", "You'll probably find me…", "The ritual that keeps me grounded…", "My favourite way to unwind…", "The hobby I always come back to…"],
  "First dates": ["Our first date should involve…", "A low-key first date I'd love…", "Something we could try together…", "The best first-date question…", "Pick the activity and I'll bring…"],
  "Unpopular opinions": ["My most unpopular opinion…", "A hill I'll happily die on…", "A trend I never understood…", "An underrated way to spend an afternoon…", "Something everyone should try once…"],
  "Interesting experiences": ["The most spontaneous thing I've done…", "A random fact I love…", "Ask me about", "A happy accident that changed my plans…", "The best advice I've heard from a stranger…"],
};
const questions = new Set(Object.values(catalogue).flat());

export function readPrompts(values: FormData): PromptItem[] {
  return values.getAll("prompt-question").map((question, index) => ({
    question: String(question).trim(),
    answer: String(values.getAll("prompt-answer")[index] ?? "").trim(),
  })).filter(({ question, answer }) => question && answer);
}

export function PromptFields({ initial }: { initial: PromptItem[] }) {
  const [items, setItems] = useState(() => initial.map((item, index) => ({ ...item, key: index })));
  const [next, setNext] = useState(initial.length);

  function move(index: number, delta: number) {
    const reordered = [...items];
    [reordered[index], reordered[index + delta]] = [reordered[index + delta], reordered[index]];
    setItems(reordered);
  }

  return <div className="rich-editor">
    {items.map((item, index) => <fieldset key={item.key} className="rich-field">
      <legend>Prompt {index + 1}</legend>
      <label>Question
        <select name="prompt-question" value={item.question} required onChange={event =>
          setItems(items.map(p => p.key === item.key ? { ...p, question: event.target.value } : p))}>
          <option value="">Choose a prompt</option>
          {item.question && !questions.has(item.question) && <option value={item.question}>{item.question}</option>}
          {Object.entries(catalogue).map(([category, prompts]) => <optgroup label={category} key={category}>
            {prompts.map(question => <option key={question}>{question}</option>)}
          </optgroup>)}
        </select>
      </label>
      <label>Answer
        <textarea name="prompt-answer" defaultValue={item.answer} rows={3} maxLength={400} required />
      </label>
      <div className="profile-actions">
        <button type="button" className="interaction-button" disabled={!index} onClick={() => move(index, -1)}
          aria-label={`Move prompt ${index + 1} earlier`}>Move earlier</button>
        <button type="button" className="interaction-button" disabled={index === items.length - 1} onClick={() => move(index, 1)}
          aria-label={`Move prompt ${index + 1} later`}>Move later</button>
        <button type="button" className="interaction-button" onClick={() => setItems(items.filter(p => p.key !== item.key))}
          aria-label={`Remove prompt ${index + 1}`}>Remove</button>
      </div>
    </fieldset>)}
    {items.length < 4 && <button type="button" className="interaction-button" onClick={() => {
      setItems([...items, { question: "", answer: "", key: next }]);
      setNext(next + 1);
    }}>Add a prompt</button>}
  </div>;
}
