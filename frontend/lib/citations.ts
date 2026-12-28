import { getDocument } from "@/services/documents";
import type { Citation } from "@/types/api";

const nameCache = new Map<string, string>();

/**
 * Resolves citation document ids to their display names using the
 * backend document endpoint. Ids that cannot be resolved are omitted so
 * the UI can fall back to showing the raw id instead of a made-up name.
 */
export async function resolveDocumentNames(
  tenantId: string,
  documentIds: string[],
): Promise<Record<string, string>> {
  const missing = [...new Set(documentIds)].filter(
    (id) => id && !nameCache.has(id),
  );

  await Promise.all(
    missing.map(async (id) => {
      try {
        const document = await getDocument(tenantId, id);
        nameCache.set(id, document.original_filename);
      } catch {
        /* leave unresolved; caller renders the id */
      }
    }),
  );

  const result: Record<string, string> = {};
  for (const id of new Set(documentIds)) {
    const name = nameCache.get(id);
    if (name) result[id] = name;
  }

  return result;
}

export function buildCitationCacheKey(tenantId: string): string {
  return `personarag.citations.v1.${tenantId}`;
}

export interface StoredCitationEntry {
  content: string;
  citations: Citation[];
}

export function readCitationCache(
  tenantId: string,
  conversationId: string,
): StoredCitationEntry[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(buildCitationCacheKey(tenantId));
    if (!raw) return [];
    const parsed = JSON.parse(raw) as Record<string, StoredCitationEntry[]>;
    return parsed[conversationId] ?? [];
  } catch {
    return [];
  }
}

export function writeCitationCache(
  tenantId: string,
  conversationId: string,
  entry: StoredCitationEntry,
): void {
  if (typeof window === "undefined") return;
  try {
    const key = buildCitationCacheKey(tenantId);
    const raw = window.localStorage.getItem(key);
    const parsed = raw
      ? (JSON.parse(raw) as Record<string, StoredCitationEntry[]>)
      : {};

    const existing = parsed[conversationId] ?? [];
    const next = [
      ...existing.filter((item) => item.content !== entry.content),
      entry,
    ].slice(-50);

    parsed[conversationId] = next;
    window.localStorage.setItem(key, JSON.stringify(parsed));
  } catch {
    /* storage full or unavailable — citations degrade gracefully */
  }
}
