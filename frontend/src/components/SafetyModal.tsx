import { useState } from "react";
import { InteractionDialog } from "@/components/InteractionDialog";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";

interface SafetyModalProps {
  targetUserId: number;
  targetName: string;
  voiceId?: string;
  reportPath?: string;
  reportTitle?: string;
  moment?: boolean;
  onClose: () => void;
  onActionComplete?: (action: "block" | "report") => void;
}

export function SafetyModal({ targetUserId, targetName, voiceId, reportPath, reportTitle, moment, onClose, onActionComplete }: SafetyModalProps) {
  const pushToast = useAuthStore((state) => state.pushToast);
  const [category, setCategory] = useState(voiceId ? "inappropriate_content" : "harassment");
  const [details, setDetails] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [confirmBlock, setConfirmBlock] = useState(false);
  const [error, setError] = useState("");

  async function submit(action: "block" | "report") {
    if (submitting) return;
    setSubmitting(true);
    setError("");
    try {
      if (action === "block") {
        await apiFetch(`/api/v1/safety/block/${targetUserId}`, { method: "POST" });
      } else {
        await apiFetch(reportPath ?? "/api/v1/safety/report", {
          method: "POST",
          body: JSON.stringify({ reported_user_id: targetUserId, category, details: details.trim(), voice_id: voiceId }),
        });
      }
      pushToast({ title: action === "block" ? `Blocked ${targetName}` : "Report submitted", tone: "success" });
      onActionComplete?.(action);
      onClose();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Request failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return <InteractionDialog title={confirmBlock ? `Block ${targetName}?` : reportTitle ?? (voiceId ? "Report voice prompt" : "Safety & Moderation")}
    onClose={onClose} closeable={!submitting}>
    {confirmBlock ? <>
      <p>Blocking closes your conversation and prevents future contact through Discovery.</p>
      <div className="like-actions">
        <button className="interaction-button" disabled={submitting} onClick={() => setConfirmBlock(false)}>Cancel</button>
        <button className="interaction-button primary" disabled={submitting} onClick={() => void submit("block")}>Confirm block</button>
      </div>
    </> : <>
      {!voiceId && !reportTitle && <button type="button" className="interaction-button" onClick={() => setConfirmBlock(true)}>Block {targetName}</button>}
      <form className="chat-report" onSubmit={(event) => {
        event.preventDefault();
        if (details.trim().length >= 5) void submit("report");
      }}>
        <label>Report category
          <select value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="harassment">Harassment or bullying</option>
            <option value="fake_profile">Fake profile or impersonation</option>
            <option value="underage">Suspected under-18 user</option>
            <option value="spam">Spam or commercial promotion</option>
            <option value="inappropriate_content">Inappropriate content</option>
            {moment && <>
              <option value="bullying">Bullying</option>
              <option value="discrimination">Discrimination</option>
              <option value="unwanted_sexual_content">Unwanted sexual content</option>
              <option value="private_information">Private information disclosure</option>
              <option value="unsafe_activity">Unsafe activity</option>
            </>}
            <option value="other">Other safety concern</option>
          </select>
        </label>
        <label>What happened?
          <textarea rows={3} required minLength={5} maxLength={1000} value={details}
            onChange={(event) => setDetails(event.target.value)} />
        </label>
        <button className="interaction-button primary" disabled={submitting || details.trim().length < 5}>Submit report</button>
      </form>
    </>}
    {error && <p role="alert">{error}</p>}
  </InteractionDialog>;
}
