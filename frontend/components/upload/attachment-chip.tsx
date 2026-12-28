"use client";

import { Check, FileText, Loader2, X } from "lucide-react";

import { Progress } from "@/components/ui/progress";
import { Button } from "@/components/ui/button";
import { formatBytes } from "@/lib/format";
import type { ComposerAttachment } from "@/hooks/use-attachments";
import { cn } from "cn";

interface AttachmentChipProps {
  attachment: ComposerAttachment;
  onRemove: () => void;
}

export function AttachmentChip({ attachment, onRemove }: AttachmentChipProps) {
  const isError = attachment.status === "error";

  return (
    <div
      className={cn(
        "group relative w-56 rounded-lg border bg-card px-2.5 py-2 text-left shadow-sm",
        isError ? "border-destructive/60" : "border-border",
      )}
    >
      <div className="flex items-start gap-2">
        <span
          className={cn(
            "mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-md",
            isError
              ? "bg-destructive/10 text-destructive"
              : "bg-primary/10 text-primary",
          )}
        >
          <FileText className="size-3.5" />
        </span>

        <div className="min-w-0 flex-1">
          <p className="truncate text-xs font-medium" title={attachment.name}>
            {attachment.name}
          </p>
          <p
            className={cn(
              "text-[11px]",
              isError ? "text-destructive" : "text-muted-foreground",
            )}
          >
            {isError
              ? (attachment.error ?? "Failed")
              : attachment.status === "ready"
                ? `${formatBytes(attachment.size)} · Ready`
                : `${formatBytes(attachment.size)} · ${
                    attachment.status === "uploading"
                      ? "Uploading"
                      : "Indexing"
                  }`}
          </p>
        </div>

        <Button
          variant="ghost"
          size="icon-xs"
          className="size-5 text-muted-foreground opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
          onClick={onRemove}
          aria-label={`Remove ${attachment.name}`}
        >
          <X />
        </Button>
      </div>

      {attachment.status === "uploading" && (
        <Progress value={attachment.progress} className="mt-1.5 h-1" />
      )}

      {attachment.status === "processing" && (
        <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-muted">
          <div className="h-full w-1/3 animate-pulse rounded-full bg-primary/60" />
        </div>
      )}

      {attachment.status === "ready" && (
        <span className="absolute -top-1.5 -right-1.5 flex size-4 items-center justify-center rounded-full bg-primary text-primary-foreground">
          <Check className="size-2.5" />
        </span>
      )}

      {attachment.status === "uploading" && (
        <span className="absolute -top-1.5 -right-1.5 flex size-4 items-center justify-center rounded-full bg-muted text-muted-foreground">
          <Loader2 className="size-2.5 animate-spin" />
        </span>
      )}
    </div>
  );
}
