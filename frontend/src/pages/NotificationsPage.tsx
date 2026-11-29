import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { apiFetch } from "@/lib/api";
import { EngagementPage, Retry } from "@/pages/EngagementPages";
import type { NotificationItem } from "@/types/api";

const path = "/api/v1/notifications";
const labels = { match: "Matches and notes", secret_crush: "Secret Crush", message: "Messages", activity: "Hangouts" };
type Category = keyof typeof labels;
type Preferences = Record<Category, boolean>;

export function NotificationList({ rows, onNavigate, compact = false }: {
  rows: NotificationItem[]; onNavigate?: () => void; compact?: boolean;
}) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [view, setView] = useState<"all" | "unread">("all");
  const read = useMutation({
    mutationFn: ({ id }: { id?: number; href?: string }) => apiFetch(path + (id ? "/" + id + "/read" : "/read-all"), { method: "POST" }),
    onSuccess: (_, { href }) => {
      void client.invalidateQueries({ queryKey: ["notifications"] });
      if (href) { onNavigate?.(); navigate(href); }
    },
  });
  const filtered = (view === "all" ? rows : rows.filter((row) => !row.is_read));
  return <div className="engagement-inbox">
    {!compact && <div className="engagement-actions">
      <button className="interaction-button" aria-pressed={view === "all"} onClick={() => setView("all")}>All</button>
      <button className="interaction-button" aria-pressed={view === "unread"} onClick={() => setView("unread")}>Unread</button>
    </div>}
    {rows.some((row) => !row.is_read) && <button className="interaction-button" disabled={read.isPending}
      onClick={() => read.mutate({})}>Mark all read</button>}
    {read.error && <p className="campus-error" role="alert">{read.error.message}</p>}
    {!filtered.length && <p className="campus-muted">{view === "all" ? "No notifications yet." : "You’re caught up."}</p>}
    <ul className="engagement-notices">{filtered.map((row) => {
      const href = row.link && /^\/(?:chat\/\d+|likes|activities|secret-crush)$/.test(row.link) ? row.link : undefined;
      return <li key={row.id} className={row.is_read ? "" : "engagement-unread"}>
        <div><small>{labels[row.type as Category] ?? "AfterClass"} · {row.is_read ? "Read" : "Unread"}</small>
          <p><strong>{row.title}</strong></p><p>{row.body}</p>
        </div>
        <div className="engagement-actions">
          {href && <button className="interaction-button" disabled={read.isPending} onClick={() => {
            if (row.is_read) { onNavigate?.(); navigate(href); } else read.mutate({ id: row.id, href });
          }}>Open</button>}
          {!row.is_read && <button className="interaction-button" disabled={read.isPending}
            onClick={() => read.mutate({ id: row.id })}>Mark read</button>}
        </div>
      </li>;
    })}</ul>
  </div>;
}

export function NotificationsPage() {
  const client = useQueryClient();
  const rows = useQuery({ queryKey: ["notifications"], queryFn: () => apiFetch<NotificationItem[]>(path) });
  const settings = useQuery({ queryKey: ["notification-preferences"], queryFn: () => apiFetch<Preferences>(path + "/preferences") });
  const save = useMutation({
    mutationFn: (update: Partial<Preferences>) => apiFetch<Preferences>(path + "/preferences", {
      method: "PUT", body: JSON.stringify(update),
    }),
    onSuccess: (value) => client.setQueryData(["notification-preferences"], value),
  });
  return <EngagementPage title="Notifications">
    <section className="engagement-feature">
      <h2>In-app preferences</h2><p>Choose which future updates appear in this inbox.</p>
      {settings.isPending && <p role="status">Loading preferences…</p>}
      {settings.isError && <Retry label="Couldn’t load preferences." run={() => void settings.refetch()} />}
      {settings.data && <div className="engagement-preferences">{Object.entries(labels).map(([key, value]) =>
        <label className="engagement-check" key={key}>
          <input type="checkbox" checked={settings.data![key as Category]} disabled={save.isPending}
            onChange={(event) => save.mutate({ [key]: event.currentTarget.checked })} /> {value}
        </label>
      )}</div>}
      {save.isSuccess && <p role="status" className="campus-muted">Preferences saved.</p>}
      {save.error && <p role="alert" className="campus-error">{save.error.message}</p>}
    </section>
    <h2 className="engagement-section-title">Inbox</h2>
    {rows.isPending && <p className="campus-state" role="status">Loading notifications…</p>}
    {rows.isError && <Retry label="Couldn’t load notifications." run={() => void rows.refetch()} />}
    {rows.data && <NotificationList rows={rows.data} />}
    <Link className="campus-back" to="/profile">Back to profile</Link>
  </EngagementPage>;
}
