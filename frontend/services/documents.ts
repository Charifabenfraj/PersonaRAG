import type { AxiosProgressEvent } from "axios";
import axios from "axios";

import { api, getApiErrorMessage } from "@/services/api";
import {
  DOCUMENT_POLL_INTERVAL_MS,
  DOCUMENT_PROCESSING_TIMEOUT_MS,
} from "@/lib/constants";
import type { DocumentPublic } from "@/types/api";

export interface ListDocumentsParams {
  skip?: number;
  limit?: number;
}

export async function listDocuments(
  tenantId: string,
  params: ListDocumentsParams = {},
): Promise<DocumentPublic[]> {
  const { data } = await api.get<DocumentPublic[]>(
    `/tenants/${tenantId}/documents`,
    { params: { skip: params.skip ?? 0, limit: params.limit ?? 100 } },
  );
  return data;
}

export async function getDocument(
  tenantId: string,
  documentId: string,
): Promise<DocumentPublic> {
  const { data } = await api.get<DocumentPublic>(
    `/tenants/${tenantId}/documents/${documentId}`,
  );
  return data;
}

export async function listDocumentVersions(
  tenantId: string,
  documentId: string,
): Promise<DocumentPublic[]> {
  const { data } = await api.get<DocumentPublic[]>(
    `/tenants/${tenantId}/documents/${documentId}/versions`,
  );
  return data;
}

/**
 * Fetch the raw file bytes and open them in a new tab for preview.
 * Falls back to a download when the browser blocks popups.
 */
export async function openDocumentFile(
  tenantId: string,
  documentId: string,
  filename: string,
): Promise<void> {
  try {
    const { data } = await api.get(
      `/tenants/${tenantId}/documents/${documentId}/file`,
      { responseType: "blob" },
    );

    const url = URL.createObjectURL(data);
    const opened = window.open(url, "_blank", "noopener");

    if (!opened) {
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      anchor.click();
    }

    window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (error) {
    // Blob responses carry the JSON error payload as a Blob — unwrap it
    // so the user sees the real backend message.
    let detail: string | undefined;

    if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
      try {
        const parsed = JSON.parse(
          await error.response.data.text(),
        ) as { detail?: string };
        detail = typeof parsed.detail === "string" ? parsed.detail : undefined;
      } catch {
        detail = undefined;
      }
    }

    throw new Error(detail?.trim() || getApiErrorMessage(error));
  }
}

/** Upload a file to the backend. Returns the registered document. */
export async function uploadDocument(
  tenantId: string,
  file: File,
  onProgress?: (percent: number) => void,
): Promise<DocumentPublic> {
  const formData = new FormData();
  formData.append("file", file);

  const { data } = await api.post<DocumentPublic>(
    `/tenants/${tenantId}/documents`,
    formData,
    {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 180_000,
      onUploadProgress: (event: AxiosProgressEvent) => {
        if (!onProgress || !event.total) return;
        onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
      },
    },
  );

  return data;
}

export interface WaitForDocumentOptions {
  timeoutMs?: number;
  intervalMs?: number;
  onStatus?: (document: DocumentPublic) => void;
}

/**
 * Poll the backend until the document leaves the "uploaded"/"processing"
 * state. Rejects on timeout or when processing fails.
 */
export async function waitForDocumentReady(
  tenantId: string,
  documentId: string,
  options: WaitForDocumentOptions = {},
): Promise<DocumentPublic> {
  const timeoutMs = options.timeoutMs ?? DOCUMENT_PROCESSING_TIMEOUT_MS;
  const intervalMs = options.intervalMs ?? DOCUMENT_POLL_INTERVAL_MS;
  const deadline = Date.now() + timeoutMs;

  let latest = await getDocument(tenantId, documentId);
  options.onStatus?.(latest);

  while (latest.status === "uploaded" || latest.status === "processing") {
    if (Date.now() > deadline) {
      throw new Error(
        `Processing is taking longer than expected for "${latest.original_filename}". You can check its status in My Documents.`,
      );
    }

    await new Promise((resolve) => setTimeout(resolve, intervalMs));
    latest = await getDocument(tenantId, documentId);
    options.onStatus?.(latest);
  }

  if (latest.status === "failed") {
    throw new Error(
      `The document "${latest.original_filename}" failed to process. Remove it and try again.`,
    );
  }

  return latest;
}
