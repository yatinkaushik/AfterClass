import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useAuthStore } from "@/stores/authStore";

export function useRealtimeSocket() {
  const accessToken = useAuthStore((s) => s.accessToken);
  const pushToast = useAuthStore((s) => s.pushToast);
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!accessToken) return;

    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${proto}//${window.location.host}/ws?token=${encodeURIComponent(accessToken)}`;
    let ws: WebSocket | null = new WebSocket(wsUrl);
    let pingTimer: number | undefined;

    ws.onopen = () => {
      pingTimer = window.setInterval(() => {
        if (ws?.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }));
        }
      }, 25000);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type === "new_message") {
          queryClient.invalidateQueries({ queryKey: ["matches"] });
          queryClient.invalidateQueries({ queryKey: ["messages", data.payload.match_id] });
        } else if (data.type === "new_match") {
          queryClient.invalidateQueries({ queryKey: ["matches"] });
          pushToast({
            title: "It's an AfterClass Match!",
            body: `You matched with ${data.payload.with_user} (${data.payload.score}% compatible)`,
            tone: "rose",
          });
        } else if (data.type === "secret_crush_reveal") {
          queryClient.invalidateQueries({ queryKey: ["secret-crushes"] });
          queryClient.invalidateQueries({ queryKey: ["matches"] });
          pushToast({
            title: "Secret Crush Mutual Reveal!",
            body: `You and @${data.payload.handle} both added each other!`,
            tone: "rose",
          });
        } else if (data.type === "notification") {
          queryClient.invalidateQueries({ queryKey: ["notifications"] });
        }
      } catch {
        // Ignore malformed frames
      }
    };

    return () => {
      if (pingTimer) window.clearInterval(pingTimer);
      ws?.close();
      ws = null;
    };
  }, [accessToken, pushToast, queryClient]);
}
