/** Shared application constants. */

export const API_BASE_PATH = "/api";

/** Mirrors backend settings.MAX_DOCUMENT_SIZE_MB (backend/app/core/config.py). */
export const MAX_DOCUMENT_SIZE_MB = 20;
export const MAX_DOCUMENT_SIZE_BYTES = MAX_DOCUMENT_SIZE_MB * 1024 * 1024;

/** Mirrors backend settings.ALLOWED_DOCUMENT_EXTENSIONS. */
export const ALLOWED_DOCUMENT_EXTENSIONS = [
  ".pdf",
  ".docx",
  ".pptx",
  ".txt",
  ".png",
  ".jpg",
  ".jpeg",
  ".webp",
  ".gif",
] as const;

export const ALLOWED_FILE_TYPES =
  "application/pdf,.pdf,.docx,.pptx,.txt,image/png,image/jpeg,image/webp,image/gif,.png,.jpg,.jpeg,.webp,.gif";

/** How long the composer waits for a document to finish indexing. */
export const DOCUMENT_PROCESSING_TIMEOUT_MS = 120_000;
export const DOCUMENT_POLL_INTERVAL_MS = 1_500;

export const STORAGE_KEYS = {
  auth: "personarag.auth.v1",
  tenant: "personarag.tenant.v1",
  citations: "personarag.citations.v1",
  feedback: "personarag.feedback.v1",
} as const;

export const PAGE_TITLES: Record<string, string> = {
  "/dashboard": "Dashboard",
  "/chat": "Chat",
  "/documents": "My Documents",
  "/evaluation": "Evaluation Dashboard",
  "/settings": "Settings",
};
