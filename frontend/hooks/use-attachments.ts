"use client";

import { useCallback, useMemo, useRef, useState } from "react";

import {
  ALLOWED_DOCUMENT_EXTENSIONS,
  MAX_DOCUMENT_SIZE_BYTES,
  MAX_DOCUMENT_SIZE_MB,
} from "@/lib/constants";
import {
  uploadDocument,
  waitForDocumentReady,
} from "@/services/documents";
import type { DocumentPublic } from "@/types/api";

export type AttachmentStatus = "uploading" | "processing" | "ready" | "error";

export interface ComposerAttachment {
  id: string;
  documentId: string | null;
  name: string;
  size: number;
  fileType: string;
  status: AttachmentStatus;
  progress: number;
  error?: string;
}

export function validateFile(file: File): string | null {
  const extension = `.${file.name.split(".").pop()?.toLowerCase() ?? ""}`;

  if (
    !ALLOWED_DOCUMENT_EXTENSIONS.includes(
      extension as (typeof ALLOWED_DOCUMENT_EXTENSIONS)[number],
    )
  ) {
    return `"${file.name}" is not supported. Use ${ALLOWED_DOCUMENT_EXTENSIONS.join(", ")}.`;
  }

  if (file.size === 0) {
    return `"${file.name}" is empty.`;
  }

  if (file.size > MAX_DOCUMENT_SIZE_BYTES) {
    return `"${file.name}" is larger than the ${MAX_DOCUMENT_SIZE_MB} MB limit.`;
  }

  return null;
}

export function useAttachments(tenantId: string | null) {
  const [attachments, setAttachments] = useState<ComposerAttachment[]>([]);
  const counterRef = useRef(0);

  const patch = useCallback(
    (id: string, changes: Partial<ComposerAttachment>) => {
      setAttachments((prev) =>
        prev.map((item) => (item.id === id ? { ...item, ...changes } : item)),
      );
    },
    [],
  );

  const removeAttachment = useCallback((id: string) => {
    setAttachments((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const clear = useCallback(() => setAttachments([]), []);

  const addExistingDocuments = useCallback((documents: DocumentPublic[]) => {
    setAttachments((prev) => {
      const known = new Set(
        prev
          .map((item) => item.documentId)
          .filter((id): id is string => Boolean(id)),
      );

      const additions: ComposerAttachment[] = documents
        .filter((document) => !known.has(document.id))
        .map((document) => ({
          id: `doc-${document.id}`,
          documentId: document.id,
          name: document.original_filename,
          size: document.file_size,
          fileType: document.file_type,
          status: "ready" as const,
          progress: 100,
        }));

      return [...prev, ...additions];
    });
  }, []);

  const addFiles = useCallback(
    async (files: File[]) => {
      if (!tenantId) return;

      for (const file of files) {
        const validationError = validateFile(file);
        counterRef.current += 1;
        const id = `upload-${Date.now()}-${counterRef.current}`;

        if (validationError) {
          setAttachments((prev) => [
            ...prev,
            {
              id,
              documentId: null,
              name: file.name,
              size: file.size,
              fileType: "unknown",
              status: "error",
              progress: 0,
              error: validationError,
            },
          ]);
          continue;
        }

        setAttachments((prev) => [
          ...prev,
          {
            id,
            documentId: null,
            name: file.name,
            size: file.size,
            fileType: file.name.split(".").pop()?.toLowerCase() ?? "",
            status: "uploading",
            progress: 0,
          },
        ]);

        void (async () => {
          try {
            const document = await uploadDocument(tenantId, file, (percent) =>
              patch(id, { progress: percent }),
            );

            patch(id, {
              documentId: document.id,
              status: "processing",
              progress: 100,
            });

            await waitForDocumentReady(tenantId, document.id, {
              onStatus: (latest) => {
                if (latest.status === "processed") {
                  patch(id, { status: "ready", name: latest.original_filename });
                } else if (latest.status === "failed") {
                  patch(id, {
                    status: "error",
                    error: `Indexing failed for "${latest.original_filename}".`,
                  });
                }
              },
            });

            patch(id, { status: "ready" });
          } catch (error) {
            patch(id, {
              status: "error",
              error:
                error instanceof Error
                  ? error.message
                  : "Upload failed. Please try again.",
            });
          }
        })();
      }
    },
    [tenantId, patch],
  );

  const busy = useMemo(
    () =>
      attachments.some(
        (item) => item.status === "uploading" || item.status === "processing",
      ),
    [attachments],
  );

  const blockingErrors = useMemo(
    () => attachments.filter((item) => item.status === "error"),
    [attachments],
  );

  const readyCount = useMemo(
    () => attachments.filter((item) => item.status === "ready").length,
    [attachments],
  );

  return {
    attachments,
    busy,
    blockingErrors,
    readyCount,
    addFiles,
    addExistingDocuments,
    removeAttachment,
    clear,
  };
}
