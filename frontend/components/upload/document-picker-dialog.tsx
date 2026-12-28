"use client";

import { useMemo, useState } from "react";
import { FolderOpen, Loader2, RefreshCw } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Checkbox } from "@/components/ui/checkbox";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { getApiErrorMessage } from "@/services/api";
import { listDocuments } from "@/services/documents";
import { formatBytes, formatShortDate } from "@/lib/format";
import type { DocumentPublic } from "@/types/api";
import { cn } from "cn";

interface DocumentPickerDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  tenantId: string | null;
  selectedIds: Set<string>;
  onSelect: (documents: DocumentPublic[]) => void;
}

function statusLabel(status: DocumentPublic["status"]): string {
  switch (status) {
    case "processed":
      return "Ready";
    case "processing":
      return "Indexing";
    case "uploaded":
      return "Queued";
    default:
      return "Failed";
  }
}

export function DocumentPickerDialog({
  open,
  onOpenChange,
  tenantId,
  selectedIds,
  onSelect,
}: DocumentPickerDialogProps) {
  const [documents, setDocuments] = useState<DocumentPublic[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [localSelection, setLocalSelection] = useState<Set<string>>(new Set());

  async function load() {
    if (!tenantId) return;
    setLoading(true);
    setError(null);
    try {
      const list = await listDocuments(tenantId, { limit: 100 });
      setDocuments(list.filter((document) => document.is_current !== false));
      setLocalSelection(new Set(selectedIds));
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  function handleOpenChange(next: boolean) {
    onOpenChange(next);
    if (next) void load();
  }

  const eligible = useMemo(
    () => documents.filter((document) => document.status === "processed"),
    [documents],
  );

  function toggle(document: DocumentPublic) {
    setLocalSelection((prev) => {
      const next = new Set(prev);
      if (next.has(document.id)) next.delete(document.id);
      else next.add(document.id);
      return next;
    });
  }

  function confirm() {
    const chosen = eligible.filter((document) => localSelection.has(document.id));
    onSelect(chosen);
    onOpenChange(false);
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FolderOpen className="size-4 text-primary" />
            Choose from My Documents
          </DialogTitle>
          <DialogDescription>
            Only documents that finished indexing can be attached to a
            question.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          {loading && (
            <div className="space-y-2">
              <Skeleton className="h-14 w-full rounded-lg" />
              <Skeleton className="h-14 w-full rounded-lg" />
              <Skeleton className="h-14 w-full rounded-lg" />
            </div>
          )}

          {error && (
            <div className="rounded-lg border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm text-destructive">
              <p>{error}</p>
              <Button variant="outline" size="sm" className="mt-2" onClick={() => void load()}>
                <RefreshCw />
                Retry
              </Button>
            </div>
          )}

          {!loading && !error && documents.length === 0 && (
            <p className="rounded-lg border border-border bg-muted/40 px-3 py-4 text-center text-sm text-muted-foreground">
              No documents in this workspace yet. Upload one from the + menu.
            </p>
          )}

          {!loading && !error && documents.length > 0 && eligible.length === 0 && (
            <p className="rounded-lg border border-border bg-muted/40 px-3 py-4 text-center text-sm text-muted-foreground">
              Documents are still being indexed. They will appear here once
              processing finishes.
            </p>
          )}

          {!loading && eligible.length > 0 && (
            <ScrollArea className="max-h-72 overflow-y-auto rounded-lg border border-border">
              <ul className="divide-y divide-border">
                {documents.map((document) => {
                  const isEligible = document.status === "processed";
                  const checked = localSelection.has(document.id);

                  return (
                    <li key={document.id}>
                      <label
                        className={cn(
                          "flex cursor-pointer items-start gap-3 px-3 py-2.5",
                          !isEligible && "cursor-not-allowed opacity-60",
                        )}
                      >
                        <Checkbox
                          checked={checked}
                          disabled={!isEligible}
                          onCheckedChange={() => toggle(document)}
                          className="mt-0.5"
                        />
                        <span className="min-w-0 flex-1">
                          <span className="flex items-center gap-2">
                            <span className="truncate text-sm font-medium">
                              {document.original_filename}
                            </span>
                            <Badge
                              variant={
                                document.status === "processed"
                                  ? "default"
                                  : "secondary"
                              }
                              className="shrink-0 text-[10px]"
                            >
                              {statusLabel(document.status)}
                            </Badge>
                          </span>
                          <span className="block text-xs text-muted-foreground">
                            {formatBytes(document.file_size)} ·{" "}
                            {document.file_type.toUpperCase()} ·{" "}
                            {formatShortDate(document.created_at)}
                          </span>
                        </span>
                      </label>
                    </li>
                  );
                })}
              </ul>
            </ScrollArea>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button onClick={confirm} disabled={localSelection.size === 0}>
            {loading && <Loader2 className="animate-spin" />}
            Attach {localSelection.size > 0 ? `${localSelection.size} ` : ""}document
            {localSelection.size === 1 ? "" : "s"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
