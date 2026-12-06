import { useEffect, useRef, useState } from "react";

export function useVisibleDeadline(deadlines: (string | null | undefined)[], onExpire?: () => void) {
  const callback = useRef(onExpire);
  callback.current = onExpire;
  const [, tick] = useState(0);
  const now = Date.now();
  const next = Math.min(...deadlines.map(value => value ? Date.parse(value) : NaN).filter(value => value > now));
  useEffect(() => {
    if (!Number.isFinite(next)) return;
    const timer = window.setTimeout(() => { tick(value => value + 1); callback.current?.(); }, Math.max(0, next - Date.now() + 5));
    const wake = () => {
      if (document.visibilityState === "visible" && Date.now() >= next) {
        tick(value => value + 1);
        callback.current?.();
      }
    };
    document.addEventListener("visibilitychange", wake);
    return () => { window.clearTimeout(timer); document.removeEventListener("visibilitychange", wake); };
  }, [next]);
  return now;
}
