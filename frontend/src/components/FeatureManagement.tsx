import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { featureQuery } from "@/lib/features";

type Change = { before: boolean | null; after: boolean | null };
type Settings = {
  scope_id: number;
  can_manage_global: boolean;
  campuses: { id: number; name: string }[];
  features: { key: string; label: string; dependencies: string[] }[];
  overrides: Record<string, boolean>;
  enabled: Record<string, boolean>;
  presets: Record<string, Record<string, boolean>>;
  history: { id: number; admin_id: number; created_at: string; preset: string | null; changes: Record<string, Change> }[];
};

const path = "/api/v1/admin/features";
const state = (value: boolean | null | undefined) => value == null ? "Inherited" : value ? "Enabled" : "Disabled";

export function FeatureManagement() {
  const client = useQueryClient();
  const [scope, setScope] = useState<number>();
  const [preset, setPreset] = useState("");
  const query = useQuery({
    queryKey: ["admin-features", scope],
    queryFn: () => apiFetch<Settings>(scope === undefined ? path : path + "?scope_id=" + scope),
  });
  const update = useMutation({
    mutationFn: (body: { scope_id: number; preset?: string; changes?: Record<string, boolean | null> }) =>
      apiFetch(path, { method: "PUT", body: JSON.stringify(body) }),
    onSuccess: async () => {
      await Promise.all([client.invalidateQueries({ queryKey: ["admin-features"] }),
        client.invalidateQueries({ queryKey: featureQuery })]);
    },
  });
  const data = query.data;
  const label = (key: string) => data?.features.find((feature) => feature.key === key)?.label ?? key;

  return <section className="ac-panel rounded-2xl p-4 space-y-4">
    <h2 className="text-xl font-bold">Feature Management</h2>
    <p className="text-sm text-[var(--ac-muted)]">Manage staged releases. Campus settings can inherit the global setting. Required features control whether dependent features are available.</p>
    {query.isPending && <p role="status">Loading feature settings…</p>}
    {query.isError && <div role="alert">{query.error.message} <button className="interaction-button" onClick={() => void query.refetch()}>Retry</button></div>}
    {data && <>
      <div className="flex flex-wrap gap-3">
        <label className="grid gap-1">Scope
          <select className="ac-control rounded-xl p-2" value={data.scope_id} onChange={(event) => {
            setScope(Number(event.target.value)); setPreset(""); update.reset();
          }} disabled={update.isPending}>
            {data.can_manage_global && <option value={0}>Global</option>}
            {data.campuses.map((campus) => <option value={campus.id} key={campus.id}>{campus.name}</option>)}
          </select>
        </label>
        <label className="grid gap-1">Release preset
          <select className="ac-control rounded-xl p-2" value={preset} onChange={(event) => setPreset(event.target.value)}>
            <option value="">Choose a preset</option>
            {Object.keys(data.presets).map((name) => <option key={name}>{name}</option>)}
          </select>
        </label>
        {preset && <button type="button" className="interaction-button self-end" disabled={update.isPending}
          onClick={() => update.mutate({ scope_id: data.scope_id, preset })}>Apply preset</button>}
      </div>
      {preset && <p className="text-sm">Preset includes {data.features.filter((feature) => data.presets[preset][feature.key])
        .map((feature) => feature.label).join(", ") || "the Launch V1 core features"}.</p>}
      {update.isError && <p role="alert">{update.error.message}</p>}
      {update.isSuccess && <p role="status">Feature settings saved.</p>}
      <div className="grid gap-2 sm:grid-cols-2">
        {data.features.map(({ key, label: name, dependencies }) => <div className="ac-control rounded-xl p-3" key={key}>
          <label className="grid gap-1 font-medium">{name}
            <select className="ac-control rounded-lg p-2" value={data.overrides[key] === undefined ? "inherit" : String(data.overrides[key])}
              disabled={update.isPending} onChange={(event) => {
                const value = event.target.value;
                update.mutate({ scope_id: data.scope_id, changes: { [key]: value === "inherit" ? null : value === "true" } });
              }}>
              <option value="inherit">{data.scope_id ? "Inherit global setting" : "Use launch default"}</option>
              <option value="true">Enabled</option>
              <option value="false">Disabled</option>
            </select>
          </label>
          <p className="text-sm text-[var(--ac-muted)]">Available now · {state(data.enabled[key])}</p>
          {dependencies.length > 0 && <p className="text-sm text-[var(--ac-muted)]">Requires {dependencies.map(label).join(", ")}</p>}
        </div>)}
      </div>
      <details>
        <summary className="cursor-pointer py-2">Change history</summary>
        {!data.history.length && <p>No changes for this scope.</p>}
        <ol className="space-y-2">
          {data.history.map((row) => <li key={row.id} className="ac-control rounded-xl p-3">
            <p className="font-medium">{row.preset ?? "Individual changes"}</p>
            <p className="text-sm text-[var(--ac-muted)]">{new Date(row.created_at.endsWith("Z") ? row.created_at : row.created_at + "Z").toLocaleString()} · Administrator {row.admin_id}</p>
            <ul>{Object.entries(row.changes).map(([key, change]) => <li key={key}>{label(key)} · {state(change.before)} to {state(change.after)}</li>)}</ul>
          </li>)}
        </ol>
      </details>
    </>}
  </section>;
}
