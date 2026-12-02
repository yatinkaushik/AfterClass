import { useEffect, useRef, useState } from "react";
import { VoiceEditor } from "@/components/ProfileVoice";
import { useAuthStore } from "@/stores/authStore";

export function ChatVoiceRecorder({ thread, replyId, onSent }: { thread: string; replyId?: number; onSent: () => void }) {
  const attempt = useRef<{ audio: Blob; id: string; reply?: number }>(null);
  const request = useRef<XMLHttpRequest>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => () => {
    const xhr = request.current;
    if (xhr) {
      xhr.onload = xhr.onerror = xhr.ontimeout = null;
      xhr.abort();
    }
  }, []);

  function upload(audio: Blob): Promise<boolean> {
    const state = useAuthStore.getState();
    if (!state.accessToken) return Promise.resolve(false);
    if (attempt.current?.audio !== audio) {
      attempt.current = { audio, id: crypto.randomUUID(), reply: replyId };
    }
    const { id, reply } = attempt.current;
    return new Promise((resolve) => {
      const xhr = new XMLHttpRequest();
      const query = new URLSearchParams({ client_id: id });
      if (reply) query.set("reply_to_id", String(reply));
      request.current = xhr;
      xhr.open("POST", thread + "/voice?" + query);
      xhr.setRequestHeader("Authorization", "Bearer " + state.accessToken);
      xhr.setRequestHeader("Content-Type", "audio/wav");
      xhr.responseType = "json";
      xhr.timeout = 45_000;
      function finish(success: boolean, description?: string) {
        request.current = null;
        setBusy(false);
        if (success) {
          attempt.current = null;
          onSent();
        } else {
          setError(description || "Couldn’t send voice message. Your recording is ready to retry.");
        }
        resolve(success);
      }
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) setProgress(Math.round(event.loaded * 100 / event.total));
      };
      xhr.onload = () => {
        if (xhr.status === 401) void state.logout();
        finish(xhr.status === 201, typeof xhr.response?.detail === "string" ? xhr.response.detail : undefined);
      };
      xhr.onerror = xhr.ontimeout = () => finish(false);
      xhr.onabort = () => resolve(false);
      setError("");
      setProgress(0);
      setBusy(true);
      xhr.send(audio);
    });
  }

  return <div className="chat-recorder"><VoiceEditor chat busy={busy} progress={progress} uploadError={error} onSave={upload} /></div>;
}
