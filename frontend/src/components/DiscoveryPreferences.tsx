import { useState } from "react";
import type { DiscoveryAttribute, DiscoverySettings } from "@/types/api";

const definitions: { key: DiscoveryAttribute; label: string; reuse?: string; choices?: [string, string][] }[] = [
  { key: "intent", label: "Relationship intention", reuse: "Looking for",
    choices: [["dating", "Dating"], ["friends", "Friendship"], ["activity_partner", "Activity partner"], ["open_to_anything", "Open to anything"]] },
  { key: "communication", label: "Communication style", choices: ["Texting", "Calls", "In person", "A mix"].map(v => [v, v]) },
  { key: "languages", label: "Languages" },
  { key: "region", label: "Hometown or region" },
  { key: "food", label: "Food preferences" },
  { key: "smoking", label: "Smoking", choices: ["Never", "Occasionally", "Regularly"].map(v => [v, v]) },
  { key: "drinking", label: "Drinking", choices: ["Never", "Occasionally", "Regularly"].map(v => [v, v]) },
  { key: "social_energy", label: "Social energy", reuse: "Compatibility traits",
    choices: ["Quiet time", "A balance", "Group plans"].map(v => [v, v]) },
  { key: "hobbies", label: "Hobbies and interests", reuse: "Interests" },
  { key: "ambitions", label: "Career ambitions" },
  { key: "first_date", label: "First-date activities" },
];

export const attributeLabels = Object.fromEntries(definitions.map(item => [item.key, item.label]));

function values(raw: FormDataEntryValue | null) {
  return [...new Set(String(raw ?? "").split(",").map(item => item.trim()).filter(Boolean))];
}

export function DiscoveryPreferenceEditor({ initial, busy, onSave }: {
  initial?: DiscoverySettings; busy: boolean; onSave: (settings: DiscoverySettings) => void;
}) {
  const [modes, setModes] = useState<Record<string, string>>(() => Object.fromEntries(
    Object.entries(initial?.matching ?? {}).map(([key, value]) => [key, value.mode]),
  ));

  return <form className="profile-form" onSubmit={event => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const next: DiscoverySettings = { attributes: {}, matching: {} };

    for (const { key, reuse } of definitions) {
      next.attributes[key] = { visible: data.has(`${key}-visible`), values: reuse ? [] : values(data.get(`${key}-about`)) };
      const mode = modes[key];
      if (mode === "preferred" || mode === "dealbreaker") {
        next.matching[key] = { mode, values: values(data.get(`${key}-match`)) };
      }
    }
    onSave(next);
  }}>
    <p>Set what you share and what you look for independently. Leave your answer blank to keep it undisclosed.</p>
    <p>Preferred values help order suggestions. A dealbreaker limits Discovery to students who share a matching value on their profile.</p>
    {definitions.map(({ key, label, choices, reuse }) => {
      const attribute = initial?.attributes[key];
      const matching = initial?.matching[key];
      return <details key={key} className="matching-field">
        <summary>{label}</summary>
        {reuse ? <p>Change your answer under {reuse} in Edit profile.</p> : <label>Your answer
          {choices ? <select name={`${key}-about`} defaultValue={attribute?.values[0] ?? ""}>
            <option value="">Prefer not to say</option>
            {choices.map(([value, title]) => <option key={value} value={value}>{title}</option>)}
          </select> : <input name={`${key}-about`} defaultValue={attribute?.values.join(", ")} maxLength={248}
            placeholder="Up to five comma-separated values" />}
        </label>}
        <label className="profile-toggle">
          <span>Show on my profile</span>
          <input type="checkbox" name={`${key}-visible`} defaultChecked={attribute?.visible ?? (key === "intent" || key === "hobbies")} />
        </label>
        <label>Matching preference
          <select value={modes[key] || ""} onChange={event => setModes({ ...modes, [key]: event.target.value })}>
            <option value="">No preference</option>
            <option value="preferred">Preferred</option>
            <option value="dealbreaker">Dealbreaker</option>
          </select>
        </label>
        <label hidden={!modes[key]}>Looking for
          {choices ? <select name={`${key}-match`} defaultValue={matching?.values[0] ?? ""} required={!!modes[key]}>
            <option value="">Choose an answer</option>
            {choices.map(([value, title]) => <option key={value} value={value}>{title}</option>)}
          </select> : <input name={`${key}-match`} defaultValue={matching?.values.join(", ")} maxLength={248}
            placeholder="Up to five comma-separated values" required={!!modes[key]} />}
        </label>
      </details>;
    })}
    <button className="interaction-button primary" disabled={busy}>Save matching preferences</button>
  </form>;
}
