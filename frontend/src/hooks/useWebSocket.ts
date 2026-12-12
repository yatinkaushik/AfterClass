import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useAuthStore } from "@/stores/authStore";
import { forgetChatContent } from "@/components/chat/chatCache";

export function useRealtimeSocket() {
  const accessToken = useAuthStore((state) => state.accessToken);
  const queryClient = useQueryClient();
  const socket = useRef<WebSocket>(null);
  const [connection, setConnection] = useState<"connecting" | "connected" | "reconnecting">("connecting");
  const [typing, setTyping] = useState<number>();
  const sendTyping = useCallback((matchId: number) => {
    if (socket.current?.readyState === WebSocket.OPEN) {
      socket.current.send(JSON.stringify({ type: "typing", match_id: matchId }));
    }
  }, []);

  useEffect(() => {
    if (!accessToken) return;
    const scheme = location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${scheme}//${location.host}/api/v1/auth/ws`;
    let stopped = false;
    let attempt = 0;
    let connectedBefore = false;
    let retry: number | undefined;
    let typingTimer: number | undefined;
    let heartbeat: number | undefined;
    const invalidate = (...keys: string[]) => keys.forEach((key) => {
      void queryClient.invalidateQueries({ queryKey: [key] });
    });
    function revokeMoments() {
      for (const key of ["feed", "preview", "item", "mine", "connections"]) {
        void queryClient.resetQueries({ queryKey: ["moments", key] });
      }
      void queryClient.invalidateQueries({ queryKey: ["moments", "settings"] });
      void queryClient.resetQueries({ queryKey: ["messages"] });
      void queryClient.resetQueries({ queryKey: ["notifications"] });
      void queryClient.resetQueries({ predicate: query => query.queryKey[0] === "campus-hub"
        && typeof query.queryKey[1] === "string" && query.queryKey[1].startsWith("/conversations/") });
    }

    function revalidateExperiences() {
      // Keep the conversation picker mounted while removing cached experience content.
      void queryClient.resetQueries({ predicate: query => query.queryKey[0] === "experiences"
        && query.queryKey[1] !== "matches" && query.queryKey[1] !== "match" });
      void queryClient.invalidateQueries({ queryKey: ["experiences", "matches"] });
      void queryClient.invalidateQueries({ queryKey: ["experiences", "match"] });
    }

    function connect() {
      if (stopped) return;
      const current = new WebSocket(url);
      socket.current = current;
      let lastPong = Date.now();
      current.onopen = () => {
        if (stopped) return;
        attempt = 0;
        if (connectedBefore) {
          invalidate("release-features");
          revokeMoments();
          revalidateExperiences();
          for (const key of ["messages", "message-search", "chat-context", "games", "double-dates",
            "discovery", "weekly-pick"]) {
            void queryClient.resetQueries({ queryKey: [key] });
          }
        }
        connectedBefore = true;
        setConnection("connected");
        invalidate("matches", "messages", "match-summary", "message-search", "chat-context",
          "notifications", "likes", "secret-crushes", "blind-match", "games", "campus-hub", "double-dates", "moments", "experiences");
        heartbeat = window.setInterval(() => {
          if (current.readyState !== WebSocket.OPEN) return;
          if (Date.now() - lastPong > 45_000) current.close();
          else current.send(JSON.stringify({ type: "ping" }));
        }, 15_000);
      };
      current.onmessage = ({ data }) => {
        if (stopped) return;
        try {
          const event = JSON.parse(data);
          switch (event.type) {
            case "pong": lastPong = Date.now(); break;
            case "features_changed":
              // Drop feature-owned responses before refreshing the account's effective release settings.
              for (const key of ["release-features", "discovery", "notifications", "notification-preferences", "games",
                "experiences", "campus-hub", "double-dates", "moments", "messages", "match-summary", "matches",
                "chat-context", "profile-preview", "likes", "blind-match", "weekly-pick"]) {
                void queryClient.resetQueries({ queryKey: [key] });
              }
              break;
            case "conversation_updated":
              invalidate("matches", "match-summary", "message-search", "notifications");
              void queryClient.invalidateQueries({ queryKey: ["messages", event.payload.match_id] });
              break;
            case "conversation_closed":
            case "message_visibility_changed": {
              const { match_id, message_id, hidden } = event.payload;
              if (!Number.isSafeInteger(match_id)) break;
              if (event.type === "conversation_closed") void queryClient.resetQueries({ queryKey: ["games", "match", match_id] });
              if (event.type === "message_visibility_changed" && !Number.isSafeInteger(message_id)) break;
              void forgetChatContent(queryClient, match_id, message_id, hidden === true).then(() =>
                invalidate("matches", "messages", "match-summary", "message-search", "chat-context", "notifications"));
              break;
            }
            case "conversations_changed": invalidate("matches", "messages", "match-summary", "message-search", "chat-context", "likes", "games"); break;
            case "games_changed": invalidate("games", "experiences", "messages"); break;
            case "experiences_changed": invalidate("experiences", "games", "messages"); break;
            case "experience_access_changed":
              revalidateExperiences();
              for (const key of ["games", "messages", "notifications", "discovery", "weekly-pick", "chat-context"]) {
                void queryClient.resetQueries({ queryKey: [key] });
              }
              invalidate("matches", "match-summary");
              break;
            case "double_dates_changed": invalidate("double-dates"); break;
            case "moment_changed": invalidate("moments", "campus-hub"); break;
            case "moment_access_changed": revokeMoments(); break;
            case "double_dates_access_changed":
              void queryClient.resetQueries({ queryKey: ["double-dates"] });
              invalidate("notifications");
              break;
            case "game_access_changed":
              revalidateExperiences();
              for (const key of ["games", "messages"]) void queryClient.resetQueries({ queryKey: [key] });
              invalidate("campus-hub", "notifications");
              break;
            case "typing":
              setTyping(event.payload.match_id);
              window.clearTimeout(typingTimer);
              typingTimer = window.setTimeout(() => setTyping(undefined), 3800);
              break;
            case "blind_match_changed": invalidate("blind-match"); revokeMoments(); break;
            case "likes_changed": invalidate("likes", "matches"); break;
            case "secret_crush_reveal": invalidate("secret-crushes", "likes", "matches", "notifications"); break;
            case "notification": invalidate("notifications"); break;
          }
        } catch {
          // Malformed frames do not affect HTTP chat.
        }
      };
      current.onclose = ({ code }) => {
        window.clearInterval(heartbeat);
        if (socket.current === current) socket.current = null;
        if (stopped) return;
        setTyping(undefined);
        if (code === 4401) {
          void useAuthStore.getState().recoverSession().then((result) => {
            if (result === "unavailable" && !stopped) {
              setConnection("reconnecting");
              retry = window.setTimeout(connect, Math.min(1000 * 2 ** attempt++, 15000));
            }
          });
          return;
        }
        setConnection("reconnecting");
        retry = window.setTimeout(connect, Math.min(1000 * 2 ** attempt++, 15000));
      };
    }

    connect();
    return () => {
      stopped = true;
      window.clearTimeout(retry);
      window.clearTimeout(typingTimer);
      window.clearInterval(heartbeat);
      socket.current?.close();
      socket.current = null;
    };
  }, [accessToken, queryClient]);

  return { connection, typing, sendTyping };
}

export type RealtimeChat = ReturnType<typeof useRealtimeSocket>;
