import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { apiFetch } from "@/lib/api";
import { NotificationList } from "@/components/NotificationList";
import { EngagementPage, Retry } from "@/pages/EngagementPages";
import type { NotificationItem } from "@/types/api";

const path = "/api/v1/notifications";
const labels = { match: "Matches and notes", secret_crush: "Secret Crush", message: "Messages", activity: "Campus activity",
  conversation_reminder: "Conversation reminders", game: "Conversation games", double_date: "Double Dates", moment: "Campus Moments",
  experience: "Music and date experiences" };
type Category = keyof typeof labels;
type Preferences = Partial<Record<Category, boolean>>;

export function NotificationsPage() {
  const client = useQueryClient();
  const rows = useQuery({ queryKey: ["notifications"], queryFn: () => apiFetch<NotificationItem[]>(path) });
  const settings = useQuery({ queryKey: ["notification-preferences"], queryFn: () => apiFetch<Preferences>(path + "/preferences") });
  const save = useMutation({
    mutationFn: (update: Partial<Preferences>) => apiFetch<Preferences>(path + "/preferences", {
      method: "PUT", body: JSON.stringify(update),
    }),
    onSuccess: (value) => {
      client.setQueryData(["notification-preferences"], value);
      void client.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
  return <EngagementPage title="Notifications">
    <section className="engagement-feature">
      <h2>In-app preferences</h2><p>Choose which future updates appear in this inbox.</p>
      {settings.isPending && <p role="status">Loading preferences…</p>}
      {settings.isError && <Retry label="Couldn’t load preferences." run={() => void settings.refetch()} />}
      {settings.data && <div className="engagement-preferences">{Object.entries(labels)
        .filter(([key]) => settings.data?.[key as Category] !== undefined).map(([key, value]) =>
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
