"use client";

import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  Check,
  FolderOpen,
  Loader2,
  Paperclip,
} from "lucide-react";

import { AttachmentChip } from "@/components/upload/attachment-chip";
import { DocumentPickerDialog } from "@/components/upload/document-picker-dialog";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { ALLOWED_FILE_TYPES } from "@/lib/constants";
import type { ComposerAttachment } from "@/hooks/use-attachments";
import type { DocumentPublic } from "@/types/api";

interface ComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  sending: boolean;
  tenantId: string | null;
  attachments: ComposerAttachment[];
  attachmentsBusy: boolean;
  onFiles: (files: File[]) => void;
  onRemoveAttachment: (id: string) => void;
  onPickDocuments: (documents: DocumentPublic[]) => void;
  selectedDocumentIds: Set<string>;
}

export function Composer({
  value,
  onChange,
  onSend,
  sending,
  tenantId,
  attachments,
  attachmentsBusy,
  onFiles,
  onRemoveAttachment,
  onPickDocuments,
  selectedDocumentIds,
}: ComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [pickerOpen, setPickerOpen] = useState(false);

  useEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = `${Math.min(textarea.scrollHeight, 200)}px`;
  }, [value]);

  function handleKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (
      event.key === "Enter" &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault();
      submit();
    }
  }

  function submit() {
    if (!value.trim() || sending || attachmentsBusy) return;
    onSend();
  }

  function handleFiles(event: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    if (files.length > 0) onFiles(files);
    event.target.value = "";
  }

  const canSend = Boolean(value.trim()) && !sending && !attachmentsBusy;

  return (
    <div className="w-full">
      <div className="rounded-2xl border border-border bg-card shadow-sm transition-colors focus-within:border-primary/50">
        {attachments.length > 0 && (
          <div className="flex gap-2 overflow-x-auto border-b border-border px-3 pt-3 pb-2 scrollbar-thin">
            {attachments.map((attachment) => (
              <AttachmentChip
                key={attachment.id}
                attachment={attachment}
                onRemove={() => onRemoveAttachment(attachment.id)}
              />
            ))}
          </div>
        )}

        <div className="flex items-end gap-1.5 p-2">
          <input
            ref={fileInputRef}
            type="file"
            className="hidden"
            accept={ALLOWED_FILE_TYPES}
            multiple
            onChange={handleFiles}
          />

          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                className="mb-0.5 text-muted-foreground"
                aria-label="Add attachment"
                disabled={sending}
              >
                <Paperclip />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="w-60">
              <DropdownMenuItem onSelect={() => fileInputRef.current?.click()}>
                <Paperclip />
                Upload document
              </DropdownMenuItem>
              <DropdownMenuItem onSelect={() => setPickerOpen(true)}>
                <FolderOpen />
                Choose from My Documents
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>

          <textarea
            ref={textareaRef}
            value={value}
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
            placeholder="Ask anything about your documents…"
            className="max-h-50 min-h-10 flex-1 resize-none bg-transparent px-1 py-2 text-sm leading-6 outline-none placeholder:text-muted-foreground"
            aria-label="Message"
          />

          <Button
            size="icon"
            className="mb-0.5"
            onClick={submit}
            disabled={!canSend}
            aria-label="Send message"
          >
            {sending ? (
              <Loader2 className="animate-spin" />
            ) : (
              <ArrowUp />
            )}
          </Button>
        </div>
      </div>

      <div className="flex items-center justify-between gap-3 px-1 pt-1.5">
        <p className="text-[11px] text-muted-foreground">
          {attachmentsBusy ? (
            <span className="flex items-center gap-1.5 text-primary">
              <Loader2 className="size-3 animate-spin" />
              Waiting for documents to finish indexing…
            </span>
          ) : attachments.length > 0 ? (
            <span className="flex items-center gap-1.5 text-primary">
              <Check className="size-3" />
              {attachments.length} document
              {attachments.length === 1 ? "" : "s"} will ground this answer
            </span>
          ) : (
            "Answers are grounded in your workspace documents."
          )}
        </p>
        <p className="hidden text-[11px] text-muted-foreground sm:block">
          Enter to send · Shift + Enter for a new line
        </p>
      </div>

      <DocumentPickerDialog
        open={pickerOpen}
        onOpenChange={setPickerOpen}
        tenantId={tenantId}
        selectedIds={selectedDocumentIds}
        onSelect={onPickDocuments}
      />
    </div>
  );
}
