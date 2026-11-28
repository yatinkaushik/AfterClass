import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { AdminStats, Campus, ReportItem } from "@/types/api";

export function AdminPage() {
  const queryClient = useQueryClient();
  const pushToast = useAuthStore((s) => s.pushToast);

  const [newCampusSlug, setNewCampusSlug] = useState("");
  const [newCampusName, setNewCampusName] = useState("");
  const [newCampusShort, setNewCampusShort] = useState("");
  const [newCampusDomain, setNewCampusDomain] = useState("");
  const [newCampusCity, setNewCampusCity] = useState("Chennai");

  const { data: stats } = useQuery({
    queryKey: ["admin-stats"],
    queryFn: () => apiFetch<AdminStats>("/api/v1/admin/stats"),
  });

  const { data: reports = [] } = useQuery({
    queryKey: ["admin-reports"],
    queryFn: () => apiFetch<ReportItem[]>("/api/v1/admin/reports"),
  });

  const { data: campuses = [] } = useQuery({
    queryKey: ["admin-campuses"],
    queryFn: () => apiFetch<Campus[]>("/api/v1/admin/campuses"),
  });

  const resolveReport = async (
    reportId: number,
    status: "reviewed" | "action_taken" | "dismissed",
    suspendUser: boolean
  ) => {
    await apiFetch(`/api/v1/admin/reports/${reportId}/resolve`, {
      method: "POST",
      body: JSON.stringify({
        status,
        suspend_user: suspendUser,
        admin_notes: suspendUser ? "Suspended by campus moderation." : "Reviewed by admin.",
      }),
    });
    queryClient.invalidateQueries({ queryKey: ["admin-reports"] });
    queryClient.invalidateQueries({ queryKey: ["admin-stats"] });
    pushToast({ title: `Report #${reportId} updated (${status})`, tone: "success" });
  };

  const toggleCampus = async (id: number) => {
    await apiFetch(`/api/v1/admin/campuses/${id}/toggle`, { method: "PATCH" });
    queryClient.invalidateQueries({ queryKey: ["admin-campuses"] });
    queryClient.invalidateQueries({ queryKey: ["campuses"] });
  };

  const addCampus = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/v1/admin/campuses", {
        method: "POST",
        body: JSON.stringify({
          slug: newCampusSlug,
          name: newCampusName,
          short_name: newCampusShort,
          email_domain: newCampusDomain,
          city: newCampusCity,
          country: "India",
          spots_json: ["Main Gate", "Library Lawn", "Campus Cafe"],
        }),
      });
      setNewCampusSlug("");
      setNewCampusName("");
      setNewCampusShort("");
      setNewCampusDomain("");
      queryClient.invalidateQueries({ queryKey: ["admin-campuses"] });
      queryClient.invalidateQueries({ queryKey: ["campuses"] });
      pushToast({ title: "Campus added!", tone: "success" });
    } catch (err: any) {
      pushToast({ title: "Could not add campus", body: err.message, tone: "error" });
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex items-center gap-2.5">
        <ShieldCheck className="h-6 w-6 text-[var(--ac-rose-ink)]" />
        <div>
          <h1 className="text-2xl font-bold text-[var(--ac-text)]">Campus Moderation & Admin</h1>
          <p className="text-xs text-[var(--ac-muted)]">
            Local safety queue, metrics, and multi-university campus management.
          </p>
        </div>
      </div>

      {/* Metrics */}
      {stats && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            ["Verified Students", stats.verified_users],
            ["Active Matches", stats.active_matches],
            ["Mutual Crushes", stats.mutual_crushes],
            ["Pending Reports", stats.pending_reports],
          ].map(([label, val]) => (
            <div
              key={String(label)}
              className="rounded-2xl border border-[var(--ac-border)] bg-[var(--ac-surface)] p-4"
            >
              <p className="text-xs text-[var(--ac-muted)]">{label}</p>
              <p className="mt-1 text-2xl font-extrabold text-[var(--ac-text)]">{val}</p>
            </div>
          ))}
        </div>
      )}

      {/* Moderation Queue */}
      <div className="rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] p-6">
        <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--ac-text)]">
          <ShieldAlert className="h-4 w-4 text-[var(--ac-rose-ink)]" /> Moderation Reports
        </h2>
        <div className="mt-4 space-y-3">
          {reports.length === 0 ? (
            <p className="text-xs text-[var(--ac-muted)]">No reports in queue.</p>
          ) : (
            reports.map((r) => (
              <div
                key={r.id}
                className="flex flex-col justify-between gap-3 rounded-2xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] p-4 sm:flex-row sm:items-center"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-[var(--ac-text)]">@{r.reported_handle}</span>
                    <span className="rounded-full bg-white/10 px-2 py-0.5 text-[10px] uppercase text-[var(--ac-text)]">
                      {r.category}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                        r.status === "pending"
                          ? "bg-amber-500/20 text-[var(--ac-warning)]"
                          : "bg-emerald-500/20 text-[var(--ac-success)]"
                      }`}
                    >
                      {r.status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[var(--ac-muted)]">{r.details}</p>
                </div>

                {r.status === "pending" && (
                  <div className="flex flex-wrap gap-2">
                    <button
                      onClick={() => resolveReport(r.id, "dismissed", false)}
                      className="inline-flex items-center gap-1 rounded-xl border border-[var(--ac-border)] px-3 py-1.5 text-xs text-[var(--ac-text)] hover:bg-white/5"
                    >
                      <XCircle className="h-3.5 w-3.5" /> Dismiss
                    </button>
                    <button
                      onClick={() => resolveReport(r.id, "action_taken", true)}
                      className="inline-flex items-center gap-1 rounded-xl bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-500"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Suspend User
                    </button>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>

      {/* Multi-campus management */}
      <div className="rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] p-6">
        <h2 className="text-base font-semibold text-[var(--ac-text)]">Supported Campuses</h2>
        <div className="mt-3 space-y-2">
          {campuses.map((c) => (
            <div
              key={c.id}
              className="flex items-center justify-between rounded-2xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-4 py-3 text-xs"
            >
              <div>
                <p className="font-semibold text-[var(--ac-text)]">
                  {c.name} ({c.short_name})
                </p>
                <p className="text-[var(--ac-muted)]">
                  @{c.email_domain} · {c.city}
                </p>
              </div>
              <button
                onClick={() => toggleCampus(c.id)}
                className={`rounded-xl px-3 py-1.5 font-semibold ${
                  c.is_active
                    ? "bg-emerald-500/20 text-[var(--ac-success)]"
                    : "bg-[var(--ac-surface-2)] text-[var(--ac-muted)]"
                }`}
              >
                {c.is_active ? "Active" : "Disabled"}
              </button>
            </div>
          ))}
        </div>

        <form onSubmit={addCampus} className="mt-5 grid grid-cols-1 gap-2.5 border-t border-[var(--ac-border)] pt-4 sm:grid-cols-5">
          <input
            required
            placeholder="slug (e.g. vit-vlr)"
            value={newCampusSlug}
            onChange={(e) => setNewCampusSlug(e.target.value)}
            className="rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3 py-2 text-xs text-[var(--ac-text)]"
          />
          <input
            required
            placeholder="University Name"
            value={newCampusName}
            onChange={(e) => setNewCampusName(e.target.value)}
            className="rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3 py-2 text-xs text-[var(--ac-text)]"
          />
          <input
            required
            placeholder="Short Name"
            value={newCampusShort}
            onChange={(e) => setNewCampusShort(e.target.value)}
            className="rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3 py-2 text-xs text-[var(--ac-text)]"
          />
          <input
            required
            placeholder="domain (vit.ac.in)"
            value={newCampusDomain}
            onChange={(e) => setNewCampusDomain(e.target.value)}
            className="rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3 py-2 text-xs text-[var(--ac-text)]"
          />
          <button
            type="submit"
            className="rounded-xl bg-rose-600 px-3 py-2 text-xs font-semibold text-white hover:bg-rose-500"
          >
            Add Campus
          </button>
        </form>
      </div>
    </div>
  );
}
