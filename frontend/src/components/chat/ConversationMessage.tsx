import { useEffect, useRef } from "react";
import { Ellipsis } from "lucide-react";
import { VoicePlayback } from "@/components/ProfileVoice";
import { MomentContextLink } from "@/components/moments/MomentDisplay";
import { MusicCard } from "@/components/experiences/MusicControls";
import { MessageBubble } from "@/components/chat/ChatElements";
import type { MessageItem, Reaction } from "@/types/api";

export const reactions: Record<Reaction, { emoji: string; name: string }> = {
  heart: { emoji: "❤️", name: "Heart" },
  laugh: { emoji: "😂", name: "Laugh" },
  fire: { emoji: "🔥", name: "Fire" },
  surprise: { emoji: "😮", name: "Surprise" },
  sad: { emoji: "😢", name: "Sad" },
  thumbs_up: { emoji: "👍", name: "Thumbs up" },
};

export function quotedText(message: MessageItem) {
  return message.withdrawn ? "Message removed" : message.message_type === "voice" ? "Voice message" : message.content.slice(0, 120);
}

export function ConversationMessage({ message, myId, partner, status, onActions, onJump }: {
  message: MessageItem; myId: number; partner: string; status?: string;
  onActions: (id: number) => void; onJump: (id: number) => void;
}) {
  const mine = message.sender_id === myId;
  const timer = useRef<number | undefined>(undefined);
  const start = useRef<{ x: number; y: number }>(null);
  const button = useRef<HTMLButtonElement>(null);
  function clearPress() {
    window.clearTimeout(timer.current);
    start.current = null;
  }
  useEffect(() => clearPress, []);

  const actions = <button ref={button} type="button" className="chat-message-action" aria-label="Message actions"
    onClick={() => onActions(message.id)}>
      <Ellipsis size={16} aria-hidden="true" />
  </button>;
  if (message.withdrawn) return <MessageBubble mine={mine} time={message.created_at} actions={actions}>
    <p tabIndex={-1} id={"chat-message-" + message.id}>Message removed</p>
  </MessageBubble>;

  const quote = message.reply;
  const aria = quote?.sender_id ? (quote.sender_id === myId ? "You" : partner) : "";
  return <MessageBubble mine={mine} time={message.created_at} actions={actions}
    status={[message.edited_at ? "Edited" : "", status ?? ""].filter(Boolean).join(" · ")}>
    <div className="chat-message-body" tabIndex={-1} id={"chat-message-" + message.id}
      onPointerDown={(event) => {
        if (event.pointerType !== "touch" || (event.target as HTMLElement).closest("button,audio,select,a")) return;
        start.current = { x: event.clientX, y: event.clientY };
        timer.current = window.setTimeout(() => {
          button.current?.focus();
          onActions(message.id);
        }, 520);
      }}
      onPointerMove={(event) => {
        if (start.current && Math.hypot(start.current.x - event.clientX, start.current.y - event.clientY) > 12) clearPress();
      }}
      onPointerUp={clearPress} onPointerCancel={clearPress} onPointerLeave={clearPress}>
      {quote && (aria
        ? <button className="chat-quote" type="button" onClick={() => onJump(quote.id)}>
          <strong>{aria}</strong> {quote.content}
        </button>
        : <p className="chat-quote">Original message unavailable</p>)}
      {message.opening_question && <blockquote className="chat-quote">
        <strong>Opening Move</strong> {message.opening_question}
      </blockquote>}
      {message.profile_context && <div className="chat-quote profile-comment-context">
        <strong>{message.profile_context.unavailable ? "Profile content unavailable" : `Comment on ${message.profile_context.kind}`}</strong>
        {!message.profile_context.unavailable && <p>{message.profile_context.label}</p>}
        {message.profile_context.image_url && <img loading="lazy" src={message.profile_context.image_url}
          alt="The profile photo this comment refers to" onError={(event) => { event.currentTarget.hidden = true; }} />}
      </div>}
      {message.moment_context && <MomentContextLink context={message.moment_context} />}
      {message.music && <MusicCard music={message.music} match={message.match_id} messageId={message.id} />}
      {message.message_type === "voice"
        ? message.voice_url ? <VoicePlayback url={message.voice_url} title="Voice message" chat /> : <p>Voice message unavailable</p>
        : (!message.music || message.content !== "Shared music") && <p>{message.content}</p>}
      {!!Object.keys(message.reactions ?? {}).length && <div className="chat-reactions">
        {Object.entries(message.reactions).map(([key, count]) => {
          const reaction = reactions[key as Reaction];
          return reaction && <span title={reaction.name} aria-label={reaction.name + " " + count} key={key}>
            {reaction.emoji} {count}
          </span>;
        })}
      </div>}
    </div>
  </MessageBubble>;
}
