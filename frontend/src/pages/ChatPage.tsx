import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageCircle, Send, ShieldAlert, Sparkles, UserMinus } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { SafetyModal } from "@/components/SafetyModal";
import { useAuthStore } from "@/stores/authStore";
import type { MatchItem, MessageItem, Profile } from "@/types/api";

const ICEBREAKERS = [
  "Java Green coffee or Estancia chai?",
  "What's your go-to late night study playlist?",
  "Best food spot near Potheri?",
];

export function ChatPage() {
  const { matchId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const pushToast = useAuthStore((s) => s.pushToast);

  const [text, setText] = useState("");
  const [safetyTarget, setSafetyTarget] = useState<{ id: number; name: string } | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: () => apiFetch<Profile>("/api/v1/profile/me"),
  });

  const { data: matches = [] } = useQuery({
    queryKey: ["matches"],
    queryFn: () => apiFetch<MatchItem[]>("/api/v1/matches"),
  });

  const activeMatchId = matchId ? Number(matchId) : matches[0]?.id;
  const activeMatch = matches.find((m) => m.id === activeMatchId);

  const { data: messages = [] } = useQuery({
    queryKey: ["messages", activeMatchId],
    queryFn: () => apiFetch<MessageItem[]>(`/api/v1/matches/${activeMatchId}/messages`),
    enabled: Boolean(activeMatchId),
  });

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  const sendMessage = async (content: string, messageType: "text" | "icebreaker" = "text") => {
    if (!activeMatchId || !content.trim()) return;
    try {
      await apiFetch(`/api/v1/matches/${activeMatchId}/messages`, {
        method: "POST",
        body: JSON.stringify({ content: content.trim(), message_type: messageType }),
      });
      setText("");
      queryClient.invalidateQueries({ queryKey: ["messages", activeMatchId] });
      queryClient.invalidateQueries({ queryKey: ["matches"] });
    } catch (err: any) {
      pushToast({ title: "Message blocked", body: err.message, tone: "error" });
    }
  };

  const handleUnmatch = async () => {
    if (!activeMatch) return;
    await apiFetch(`/api/v1/matches/${activeMatch.id}`, { method: "DELETE" });
    queryClient.invalidateQueries({ queryKey: ["matches"] });
    navigate("/chat");
    pushToast({ title: `Unmatched ${activeMatch.other_user.display_name}` });
  };

  return (
    <div className="grid h-[calc(100vh-9.5rem)] grid-cols-1 overflow-hidden rounded-3xl border border-[var(--ac-border)] bg-[var(--ac-surface)] md:grid-cols-12">
      {/* Left Matches List */}
      <div className="border-b border-[var(--ac-border)] p-3 md:col-span-4 md:border-b-0 md:border-r">
        <h2 className="px-2 pb-2 text-xs font-semibold uppercase tracking-wider text-[var(--ac-muted)]">
          Matches ({matches.length})
        </h2>
        <div className="space-y-1 overflow-y-auto">
          {matches.length === 0 ? (
            <p className="p-4 text-xs text-[var(--ac-muted)]">
              No matches yet. Head to Discover or Secret Crush!
            </p>
          ) : (
            matches.map((m) => (
              <button
                key={m.id}
                onClick={() => navigate(`/chat/${m.id}`)}
                className={`flex w-full items-center gap-3 rounded-2xl p-2.5 text-left transition ${
                  m.id === activeMatchId ? "bg-rose-500/15 ring-1 ring-rose-500/30" : "hover:bg-white/5"
                }`}
              >
                <div className="h-11 w-11 shrink-0 overflow-hidden rounded-full bg-[var(--ac-surface-2)]">
                  {m.other_user.photos[0] ? (
                    <img
                      src={m.other_user.photos[0].thumb_url}
                      alt={m.other_user.display_name}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="flex h-full items-center justify-center text-xs font-bold">
                      {m.other_user.display_name.slice(0, 2)}
                    </div>
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between">
                    <span className="truncate text-sm font-semibold text-[var(--ac-text)]">
                      {m.other_user.display_name}
                    </span>
                    {m.unread_count > 0 && (
                      <span className="rounded-full bg-rose-500 px-1.5 py-0.5 text-[10px] font-bold text-white">
                        {m.unread_count}
                      </span>
                    )}
                  </div>
                  <p className="truncate text-xs text-[var(--ac-muted)]">
                    {m.last_message ||
                      (m.origin === "secret_crush" ? "Secret Crush Reveal!" : "Say hello")}
                  </p>
                </div>
              </button>
            ))
          )}
        </div>
      </div>

      {/* Right Thread */}
      <div className="flex flex-col md:col-span-8">
        {!activeMatch ? (
          <div className="flex flex-1 flex-col items-center justify-center p-8 text-center text-[var(--ac-muted)]">
            <MessageCircle className="h-10 w-10 text-[var(--ac-muted)]" />
            <p className="mt-2 text-sm">Select a match to start chatting.</p>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between border-b border-[var(--ac-border)] px-5 py-3">
              <div>
                <h3 className="text-sm font-bold text-[var(--ac-text)]">
                  {activeMatch.other_user.display_name}
                </h3>
                <p className="text-[11px] text-[var(--ac-muted)]">
                  @{activeMatch.other_user.handle} · {activeMatch.compatibility_score}% Match
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={handleUnmatch}
                  className="rounded-xl border border-[var(--ac-border)] p-2 text-[var(--ac-muted)] hover:bg-white/5 hover:text-[var(--ac-text)]"
                  title="Unmatch"
                >
                  <UserMinus className="h-4 w-4" />
                </button>
                <button
                  onClick={() =>
                    setSafetyTarget({
                      id: activeMatch.other_user.user_id,
                      name: activeMatch.other_user.display_name,
                    })
                  }
                  className="rounded-xl border border-[var(--ac-border)] p-2 text-[var(--ac-muted)] hover:bg-white/5 hover:text-[var(--ac-rose-ink)]"
                  title="Block or Report"
                >
                  <ShieldAlert className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="flex-1 space-y-2.5 overflow-y-auto p-4">
              {messages.length === 0 && (
                <div className="space-y-2 rounded-2xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] p-4 text-center">
                  <Sparkles className="mx-auto h-5 w-5 text-[var(--ac-rose-ink)]" />
                  <p className="text-xs text-[var(--ac-muted)]">Kick off a meaningful conversation:</p>
                  <div className="flex flex-wrap justify-center gap-1.5">
                    {ICEBREAKERS.map((ib) => (
                      <button
                        key={ib}
                        onClick={() => sendMessage(ib, "icebreaker")}
                        className="rounded-full border border-rose-500/30 bg-rose-500/10 px-3 py-1 text-xs text-[var(--ac-rose-ink)] hover:bg-rose-500/20"
                      >
                        {ib}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {messages.map((msg) => {
                const mine = msg.sender_id === me?.user_id;
                return (
                  <div
                    key={msg.id}
                    className={`flex ${mine ? "justify-end" : "justify-start"}`}
                  >
                    <div
                      className={`max-w-[78%] rounded-2xl px-3.5 py-2 text-sm ${
                        mine
                          ? "bg-gradient-to-br from-rose-600 to-purple-600 text-white"
                          : "bg-[var(--ac-surface-2)] text-[var(--ac-text)]"
                      }`}
                    >
                      <p>{msg.content}</p>
                      <span className="mt-0.5 block text-[10px] opacity-65">
                        {new Date(msg.created_at).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </span>
                    </div>
                  </div>
                );
              })}
              <div ref={bottomRef} />
            </div>

            <div className="flex items-center gap-1.5 overflow-x-auto border-t border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-3 py-1.5">
              <span className="shrink-0 text-[10px] font-semibold uppercase tracking-wider text-[var(--ac-muted)]">
                Games:
              </span>
              {[
                "Two Truths & a Lie: I'll go first!",
                "Would You Rather: 8 AM lab every day OR 3-hour Saturday seminar?",
                "Quick Vibe Check: Java Green coffee or Estancia chai?",
              ].map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => sendMessage(prompt, "icebreaker")}
                  className="shrink-0 rounded-full border border-[var(--ac-border)] bg-[var(--ac-surface)] px-2.5 py-1 text-[11px] text-[var(--ac-text)] hover:border-rose-500/40 hover:text-[var(--ac-rose-ink)]"
                >
                  {prompt.split(":")[0]}
                </button>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage(text);
              }}
              className="flex items-center gap-2 border-t border-[var(--ac-border)] p-3"
            >
              <input
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={`Message ${activeMatch.other_user.display_name}...`}
                className="flex-1 rounded-xl border border-[var(--ac-border)] bg-[var(--ac-surface-2)] px-4 py-2.5 text-sm text-[var(--ac-text)] outline-none focus:border-rose-500"
              />
              <button
                type="submit"
                className="flex h-10 w-10 items-center justify-center rounded-xl bg-rose-600 text-white hover:bg-rose-500"
                aria-label="Send message"
              >
                <Send className="h-4 w-4" />
              </button>
            </form>
          </>
        )}
      </div>

      {safetyTarget && (
        <SafetyModal
          targetUserId={safetyTarget.id}
          targetName={safetyTarget.name}
          onClose={() => setSafetyTarget(null)}
          onActionComplete={() => {
            queryClient.invalidateQueries({ queryKey: ["matches"] });
            navigate("/chat");
          }}
        />
      )}
    </div>
  );
}
