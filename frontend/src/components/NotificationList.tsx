import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { apiFetch } from "@/lib/api";
import { useVisibleDeadline } from "@/hooks/useVisibleDeadline";
import type { NotificationItem } from "@/types/api";
import "@/styles/engagement.css";

const path = "/api/v1/notifications";
const labels = { profile: "Profile", account: "Account", safety: "Safety", verification: "Verification", discovery: "Discover",
  match: "Matches and notes", secret_crush: "Secret Crush", message: "Messages", activity: "Campus activity",
  conversation_reminder: "Conversation reminders", game: "Conversation games", double_date: "Double Dates", moment: "Campus Moments",
  experience: "Music and date experiences" };
type Category = keyof typeof labels;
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
  const dismiss = useMutation({
    mutationFn: (id: number) => apiFetch(path + "/" + id + "/reminder", { method: "DELETE" }),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const now = useVisibleDeadline(rows.map(row => row.expires_at));
  const visible = rows.filter(row => !row.expires_at || Date.parse(row.expires_at) > now);
  const filtered = view === "all" ? visible : visible.filter(row => !row.is_read);
  return <div className="engagement-inbox">
    {!compact && <div className="engagement-actions">
      <button className="interaction-button" aria-pressed={view === "all"} onClick={() => setView("all")}>All</button>
      <button className="interaction-button" aria-pressed={view === "unread"} onClick={() => setView("unread")}>Unread</button>
    </div>}
    {visible.some((row) => !row.is_read) && <button className="interaction-button" disabled={read.isPending}
      onClick={() => read.mutate({})}>Mark all read</button>}
    {read.error && <p className="campus-error" role="alert">{read.error.message}</p>}
    {dismiss.error && <p className="campus-error" role="alert">{dismiss.error.message}</p>}
    {!filtered.length && <p className="campus-muted">{view === "all" ? "No notifications yet." : "You’re caught up."}</p>}
    <ul className="engagement-notices">{filtered.map((row) => {
      const href = row.link && /^\/(?:chat\/\d+|likes|activities|secret-crush|moments|(?:music|date-experiences)\?match=\d+|campus\?view=requests|double-dates(?:\?tab=groups&room=[a-f0-9]{32})?)$/.test(row.link)
        || row.link === "/profile" || row.link === "/discover" ? row.link ?? undefined : undefined;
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
          {row.type === "conversation_reminder" && <button className="interaction-button" disabled={dismiss.isPending}
            onClick={() => dismiss.mutate(row.id)}>Dismiss reminder</button>}
        </div>
      </li>;
    })}</ul>
  </div>;
}
