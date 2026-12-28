"use client";

import { useEffect, useState } from "react";
import { FileText } from "lucide-react";

import { DocumentStatusBadge } from "@/components/documents/document-status-badge";
import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { formatBytes, formatDate } from "@/lib/format";
import { getApiErrorMessage } from "@/services/api";
import { listDocumentVersions } from "@/services/documents";
import type { DocumentPublic } from "@/types/api";

interface DocumentDetailsDialogProps {
  document: DocumentPublic | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  tenantId: string | null;
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 py-1.5">
      <dt className="shrink-0 text-xs text-muted-foreground">{label}</dt>
      <dd className="min-w-0 truncate text-right text-xs font-medium">
        {value}
      </dd>
    </div>
  );
}

export function DocumentDetailsDialog({
  document,
  open,
  onOpenChange,
  tenantId,
}: DocumentDetailsDialogProps) {
  const [versions, setVersions] = useState<DocumentPublic[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !document || !tenantId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);

    listDocumentVersions(tenantId, document.id)
      .then((list) => {
        if (!cancelled) setVersions(list);
      })
      .catch((err) => {
        if (!cancelled) setError(getApiErrorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [open, document, tenantId]);

  if (!document) return null;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <span className="flex size-8 items-center justify-center rounded-md bg-primary/10 text-primary">
              <FileText className="size-4" />
            </span>
            <span className="truncate">{document.original_filename}</span>
          </DialogTitle>
          <DialogDescription>
            {formatBytes(document.file_size)} · {document.file_type.toUpperCase()} ·
            uploaded {formatDate(document.created_at)}
          </DialogDescription>
        </DialogHeader>

        <div className="flex items-center gap-2">
          <DocumentStatusBadge status={document.status} />
          <Badge variant="outline">
            Version {document.version}
            {document.is_current ? " · current" : ""}
          </Badge>
          {document.page_count != null && (
            <Badge variant="outline">{document.page_count} pages</Badge>
          )}
        </div>

        {document.status === "failed" && (
          <p className="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-xs text-destructive">
            Indexing failed for this document. Upload it again to retry — no
            partial content was added to the search index.
          </p>
        )}

        <dl className="divide-y divide-border rounded-lg border border-border px-3">
          <Row label="Stored filename" value={document.filename} />
          <Row label="Content type" value={document.content_type} />
          {document.language && <Row label="Language" value={document.language} />}
          <Row label="Uploaded" value={formatDate(document.created_at)} />
          <Row label="Last updated" value={formatDate(document.updated_at)} />
          <Row label="Uploaded by" value={document.uploaded_by} />
          <Row label="Document ID" value={document.id} />
        </dl>

        <div>
          <p className="mb-1.5 text-xs font-medium text-muted-foreground">
            Version history
          </p>

          {loading && (
            <div className="space-y-1.5">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          )}

          {error && (
            <p className="text-xs text-destructive">{error}</p>
          )}

          {!loading && !error && versions.length === 0 && (
            <p className="text-xs text-muted-foreground">No versions found.</p>
          )}

          {!loading && versions.length > 0 && (
            <ul className="space-y-1.5">
              {versions.map((version) => (
                <li
                  key={version.id}
                  className="flex items-center justify-between gap-3 rounded-md border border-border px-3 py-2 text-xs"
                >
                  <span className="min-w-0">
                    <span className="block truncate font-medium">
                      v{version.version}
                      {version.is_current && (
                        <span className="ms-1.5 text-primary">current</span>
                      )}
                    </span>
                    <span className="text-muted-foreground">
                      {formatDate(version.created_at)} ·{" "}
                      {formatBytes(version.file_size)}
                    </span>
                  </span>
                  <DocumentStatusBadge status={version.status} />
                </li>
              ))}
            </ul>
          )}
        </div>

        <p className="text-[11px] text-muted-foreground">
          Upload a new version from the chat composer or this page to update
          the indexed content.
        </p>
      </DialogContent>
    </Dialog>
  );
}
