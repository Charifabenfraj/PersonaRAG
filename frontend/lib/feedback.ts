import { STORAGE_KEYS } from "@/lib/constants";

export type FeedbackValue = "up" | "down";

function hash(input: string): string {
  let hash = 5381;
  for (let i = 0; i < input.length; i += 1) {
    hash = ((hash << 5) + hash + input.charCodeAt(i)) >>> 0;
  }
  return hash.toString(36);
}

function storageKey(tenantId: string): string {
  return `${STORAGE_KEYS.feedback}.${tenantId}`;
}

function readAll(tenantId: string): Record<string, FeedbackValue> {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(storageKey(tenantId));
    return raw ? (JSON.parse(raw) as Record<string, FeedbackValue>) : {};
  } catch {
    return {};
  }
}

export function readStoredFeedback(
  tenantId: string,
): Record<string, FeedbackValue> {
  return readAll(tenantId);
}

export function feedbackKey(
  conversationId: string,
  content: string,
): string {
  return `${conversationId}:${hash(content)}`;
}

export function readFeedback(
  tenantId: string,
  conversationId: string,
  content: string,
): FeedbackValue | null {
  const all = readAll(tenantId);
  return all[feedbackKey(conversationId, content)] ?? null;
}

export function writeFeedback(
  tenantId: string,
  conversationId: string,
  content: string,
  value: FeedbackValue,
): void {
  if (typeof window === "undefined") return;
  try {
    const all = readAll(tenantId);
    const key = feedbackKey(conversationId, content);
    if (all[key] === value) delete all[key];
    else all[key] = value;
    window.localStorage.setItem(storageKey(tenantId), JSON.stringify(all));
  } catch {
    /* ignore quota errors */
  }
}
