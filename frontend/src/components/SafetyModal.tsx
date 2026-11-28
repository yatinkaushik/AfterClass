import { useState } from "react";
import { ShieldAlert, Ban, X } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";

interface SafetyModalProps {
  targetUserId: number;
  targetName: string;
  onClose: () => void;
  onActionComplete?: () => void;
}

export function SafetyModal({
  targetUserId,
  targetName,
  onClose,
  onActionComplete,
}: SafetyModalProps) {
  const pushToast = useAuthStore((s) => s.pushToast);
  const [category, setCategory] = useState("harassment");
  const [details, setDetails] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleBlock = async () => {
    setSubmitting(true);
    try {
      await apiFetch(`/api/v1/safety/block/${targetUserId}`, { method: "POST" });
      pushToast({ title: `Blocked ${targetName}`, body: "They can no longer see or message you." });
      onActionComplete?.();
      onClose();
    } catch (err: any) {
      pushToast({ title: "Could not block user", body: err.message, tone: "error" });
    } finally {
      setSubmitting(false);
    }
  };

  const handleReport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (details.trim().length < 5) return;
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/safety/report", {
        method: "POST",
        body: JSON.stringify({
          reported_user_id: targetUserId,
          category,
          details,
        }),
      });
      pushToast({
        title: "Report submitted",
        body: "Campus moderation will review this promptly.",
        tone: "success",
      });
      onActionComplete?.();
      onClose();
    } catch (err: any) {
      pushToast({ title: "Report failed", body: err.message, tone: "error" });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-3xl border border-white/10 bg-zinc-900 p-6 shadow-2xl">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-rose-400">
            <ShieldAlert className="h-5 w-5" />
            <h3 className="text-lg font-semibold text-zinc-100">Safety & Moderation</h3>
          </div>
          <button
            onClick={onClose}
            className="rounded-xl p-1.5 text-zinc-400 hover:bg-white/5 hover:text-zinc-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <p className="mt-1 text-sm text-zinc-400">
          Take action regarding <span className="font-medium text-zinc-200">{targetName}</span>.
        </p>

        <button
          type="button"
          disabled={submitting}
          onClick={handleBlock}
          className="mt-4 flex w-full items-center justify-center gap-2 rounded-2xl border border-red-500/30 bg-red-500/10 px-4 py-2.5 text-sm font-medium text-red-300 transition hover:bg-red-500/20 disabled:opacity-50"
        >
          <Ban className="h-4 w-4" />
          Block {targetName} Immediately
        </button>

        <form onSubmit={handleReport} className="mt-5 space-y-3 border-t border-white/10 pt-4">
          <label className="block text-xs font-medium uppercase tracking-wider text-zinc-400">
            Or Submit a Moderation Report
          </label>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="w-full rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none focus:border-rose-500"
          >
            <option value="harassment">Harassment or bullying</option>
            <option value="fake_profile">Fake or impersonation profile</option>
            <option value="underage">Suspected under-18 user</option>
            <option value="spam">Spam or commercial promotion</option>
            <option value="inappropriate_content">Inappropriate content</option>
            <option value="other">Other safety concern</option>
          </select>
          <textarea
            rows={3}
            required
            minLength={5}
            value={details}
            onChange={(e) => setDetails(e.target.value)}
            placeholder="Describe what happened so campus moderators can review..."
            className="w-full rounded-xl border border-white/10 bg-zinc-950 p-3 text-sm text-zinc-100 placeholder:text-zinc-500 outline-none focus:border-rose-500"
          />
          <button
            type="submit"
            disabled={submitting || details.trim().length < 5}
            className="w-full rounded-xl bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-rose-500 disabled:opacity-50"
          >
            Submit Report
          </button>
        </form>
      </div>
    </div>
  );
}
