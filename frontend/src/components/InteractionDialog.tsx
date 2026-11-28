import { useEffect, useId, useRef, type ReactNode } from "react";
import { X } from "lucide-react";

export function InteractionDialog({ title, onClose, children, closeable = true }: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  closeable?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const id = useId();
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    heading.current?.focus();
    return () => element.close();
  }, []);

  function close() {
    dialog.current?.close();
    onClose();
  }

  return (
    <dialog ref={dialog} className="interaction-dialog" aria-labelledby={id}
      onCancel={(event) => { event.preventDefault(); if (closeable) close(); }}>
      <header className="interaction-dialog-header">
        <h2 id={id} ref={heading} tabIndex={-1}>{title}</h2>
        <button type="button" className="interaction-icon" aria-label="Close" disabled={!closeable} onClick={close}>
          <X size={20} aria-hidden="true" />
        </button>
      </header>
      {children}
    </dialog>
  );
}
