import type { Draft } from "@/components/moments/types";

const prefix = "afterclass:moment-draft:";

export function readMomentDraft(user: number): Draft | undefined {
  try {
    const saved = sessionStorage.getItem(prefix + user);
    return saved ? JSON.parse(saved) as Draft : undefined;
  } catch {
    return undefined;
  }
}

export function writeMomentDraft(user: number, draft: Draft | undefined) {
  try {
    if (draft) sessionStorage.setItem(prefix + user, JSON.stringify(draft));
    else sessionStorage.removeItem(prefix + user);
  } catch {
    // The composer still works when browser storage is disabled.
  }
}

export function clearMomentDrafts(except?: number) {
  try {
    for (let index = sessionStorage.length - 1; index >= 0; index--) {
      const key = sessionStorage.key(index);
      if (key?.startsWith(prefix) && key !== prefix + except) sessionStorage.removeItem(key);
    }
  } catch {
    // No private draft is available when browser storage is disabled.
  }
}
