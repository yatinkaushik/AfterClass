import { useState, type FormEvent, type ReactNode, type RefObject } from "react";
import { Send } from "lucide-react";

export function messageDate(value: string) {
  return new Date(/(?:Z|[+-]\d\d:\d\d)$/.test(value) ? value : `${value}Z`);
}

export function ChatAvatar({ name, photo }: { name: string; photo?: string }) {
  const [unavailable, setUnavailable] = useState<string>();
  return <span className="chat-avatar" aria-hidden="true">
    {photo && unavailable !== photo
      ? <img src={photo} alt="" onError={() => setUnavailable(photo)} />
      : name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("")}
  </span>;
}

export function MessageBubble({ content, time, mine, status, retry, children, actions }: {
  content?: string;
  time?: string;
  mine: boolean;
  status?: string;
  retry?: () => void;
  children?: ReactNode;
  actions?: ReactNode;
}) {
  return <li className={`chat-message ${mine ? "mine" : ""}`}>
    <div>
      {content && <p>{content}</p>}
      {children}
      <footer>
        {actions}
        {time && <time dateTime={messageDate(time).toISOString()}>
          {messageDate(time).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}
        </time>}
        {status && <span>{status}</span>}
        {retry && <button type="button" onClick={retry}>Retry</button>}
      </footer>
    </div>
  </li>;
}

export function ChatComposer({ draft, onChange, onSend, pending, input, maxLength = 2000 }: {
  draft: string;
  onChange: (value: string) => void;
  onSend: () => void;
  pending: boolean;
  maxLength?: number;
  input: RefObject<HTMLTextAreaElement | null>;
}) {
  function submit(event: FormEvent) {
    event.preventDefault();
    if (draft.trim() && !pending) onSend();
  }
  return <form className="chat-composer" onSubmit={submit}>
    <textarea ref={input} aria-label="Message" placeholder="Write a message…" value={draft}
      maxLength={maxLength} rows={2} onChange={(event) => onChange(event.target.value)}
      onKeyDown={(event) => {
        if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing || event.keyCode === 229) return;
        // On touch keyboards, Enter remains available for line breaks.
        if (matchMedia("(pointer: coarse)").matches && !event.ctrlKey && !event.metaKey) return;
        event.preventDefault();
        event.currentTarget.form?.requestSubmit();
      }} />
    <button className="chat-send" type="submit" aria-label="Send message" disabled={pending || !draft.trim()}>
      <Send size={19} aria-hidden="true" />
    </button>
  </form>;
}
