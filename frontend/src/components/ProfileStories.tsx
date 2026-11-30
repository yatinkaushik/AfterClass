import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import type { PhotoItem, Profile, ProfilePoll } from "@/types/api";

export function PhotoStoryEditor({ photo, busy, onSave }: {
  photo: PhotoItem; busy: boolean; onSave: (data: { prompt: string | null; caption: string }) => void;
}) {
  const catalogue = useQuery({
    queryKey: ["photo-prompts"], queryFn: () => apiFetch<string[]>("/api/v1/profile/photo-prompts"), staleTime: Infinity,
  });
  return <form className="profile-form rich-editor" onSubmit={event => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    onSave({ prompt: String(data.get("photo-prompt") ?? photo.prompt ?? "") || null,
      caption: String(data.get("caption") ?? "").trim() });
  }}>
    <label>Photo prompt
      <select name="photo-prompt" defaultValue={photo.prompt ?? ""} disabled={!catalogue.data}>
        <option value="">No question</option>
        {(catalogue.data ?? (photo.prompt ? [photo.prompt] : [])).map(option => <option key={option}>{option}</option>)}
      </select>
    </label>
    {catalogue.isError && <button type="button" className="interaction-button" onClick={() => void catalogue.refetch()}>Reload photo prompts</button>}
    <label>Photo caption<textarea name="caption" rows={2} maxLength={240} defaultValue={photo.caption ?? ""} /></label>
    <button className="interaction-button" disabled={busy}>Save photo story</button>
  </form>;
}

export function PollEditor({ poll, busy, onSave, onDelete }: {
  poll?: ProfilePoll | null; busy: boolean; onSave: (draft: Omit<ProfilePoll, "id">) => Promise<boolean>; onDelete: () => void;
}) {
  const [editing, setEditing] = useState(false);
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    void onSave({ question: String(values.get("question") ?? ""), answers: values.getAll("choice").map(String) })
      .then(saved => { if (saved) setEditing(false); });
  }
  return <div className="rich-editor">
    {poll && !editing && <div className="rich-field"><h3>{poll.question}</h3><ul>{poll.answers.map(answer => <li key={answer}>{answer}</li>)}</ul></div>}
    {editing ? <form className="profile-form" onSubmit={save}>
      <label>Poll question<input name="question" required minLength={3} maxLength={160} defaultValue={poll?.question} /></label>
      {[0, 1, 2].map(index => <label key={index}>Answer {index + 1}
        <input name="choice" required maxLength={100} defaultValue={poll?.answers[index]} />
      </label>)}
      <div className="profile-actions">
        <button className="interaction-button primary" disabled={busy}>Save poll</button>
        <button type="button" className="interaction-button" disabled={busy} onClick={() => setEditing(false)}>Cancel</button>
      </div>
    </form> : <div className="profile-actions">
      <button type="button" className="interaction-button" onClick={() => setEditing(true)}>{poll ? "Edit poll" : "Add a poll"}</button>
      {poll && <button type="button" className="interaction-button" disabled={busy} onClick={onDelete}>Remove poll</button>}
    </div>}
    <p>Choices stay on the viewer’s screen unless they attach a response to a like or note.</p>
  </div>;
}

export function ProfileSuggestions({ profile }: { profile: Profile }) {
  const normalize = (text: string) => text.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
  const questions = profile.prompts.map(({ question }) => normalize(question));
  const answers = profile.prompts.map(({ answer }) => normalize(answer));
  const suggestions = [];
  if (!profile.bio.trim() || !profile.photos.length || !profile.department.trim())
    suggestions.push("Fill in your campus details, write a short bio, and add a photo.");
  if (profile.prompts.length < 2) suggestions.push("Pick two prompts that show different sides of your campus life.");
  if (new Set(answers).size < answers.length || new Set(questions).size < questions.length)
    suggestions.push("Swap a repeated question or answer for a different story.");
  if (profile.prompts.some(({ answer }) => answer.trim().length < 24))
    suggestions.push("Give short answers one specific detail someone could ask you about.");
  if (!profile.interests.length) suggestions.push("Add a few interests to help people find things you share.");
  if (profile.photos.some(({ caption }) => !caption?.trim()))
    suggestions.push("Caption a photo with something the picture alone can’t tell.");
  if (profile.prompts.length && !profile.poll && !profile.prompts.some(({ answer }) => answer.includes("?")))
    suggestions.push("End an answer with a question or add a poll to give people an easy opening.");
  return <>
    <p>These suggestions are private.</p>
    {suggestions.length ? <ul className="profile-suggestions">{suggestions.map(suggestion => <li key={suggestion}>{suggestion}</li>)}</ul>
      : <p>Your profile already gives people several ways to start a conversation.</p>}
  </>;
}
