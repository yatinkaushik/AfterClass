import { useEffect, useRef, useState } from "react";

export function useVisibleDeadline(deadlines: (string | null | undefined)[], onExpire?: () => void) {
  const callback = useRef(onExpire);
  callback.current = onExpire;
  const [, tick] = useState(0);
  const now = Date.now();
  const next = Math.min(...deadlines.map(value => value ? Date.parse(value) : NaN).filter(value => value > now));
  useEffect(() => {
    if (!Number.isFinite(next)) return;
    let timer: number;
    function schedule() {
      const remaining = next - Date.now();
      if (remaining <= 0) {
        tick(value => value + 1);
        callback.current?.();
      } else {
        timer = window.setTimeout(schedule, Math.min(2_147_483_647, remaining + 5));
      }
    }
    schedule();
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
