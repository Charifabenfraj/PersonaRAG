"use client";

import { useEffect, useMemo, useState } from "react";
import { BookOpen, ChevronDown, FileText, Loader2 } from "lucide-react";

import { resolveDocumentNames } from "@/lib/citations";
import { truncateId } from "@/lib/format";
import type { Citation } from "@/types/api";
import { cn } from "cn";

interface CitationListProps {
  citations: Citation[];
  tenantId: string | null;
  className?: string;
}

export function CitationList({ citations, tenantId, className }: CitationListProps) {
  const [names, setNames] = useState<Record<string, string>>({});
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  const [loading, setLoading] = useState(false);

  const documentIds = useMemo(
    () => citations.map((citation) => citation.document_id).filter(Boolean),
    [citations],
  );

  useEffect(() => {
    if (!tenantId || documentIds.length === 0) return;
    let cancelled = false;
    setLoading(true);

    resolveDocumentNames(tenantId, documentIds)
      .then((resolved) => {
        if (!cancelled) setNames(resolved);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [tenantId, documentIds]);

  if (citations.length === 0) return null;

  return (
    <div
      className={cn(
        "mt-3 rounded-lg border border-border bg-muted/40 px-3 py-2.5",
        className,
      )}
    >
      <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">
        <BookOpen className="size-3.5" />
        Sources
        {loading && <Loader2 className="size-3 animate-spin" />}
      </div>

      <ul className="space-y-1.5">
        {citations.map((citation, index) => {
          const name =
            (citation.document_id && names[citation.document_id]) || null;
          const isOpen = Boolean(expanded[index]);

          return (
            <li key={`${citation.document_id}-${citation.chunk_id}-${index}`}>
              <button
                type="button"
                onClick={() =>
                  setExpanded((prev) => ({ ...prev, [index]: !prev[index] }))
                }
                className="flex w-full items-start gap-2 rounded-md px-1.5 py-1 text-left transition-colors hover:bg-accent/60"
              >
                <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded bg-primary/10 text-[10px] font-semibold text-primary">
                  {index + 1}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-xs font-medium text-foreground">
                    {name ?? (citation.document_id ? `Document ${truncateId(citation.document_id)}` : "Unknown document")}
                  </span>
                  <span className="block text-[11px] text-muted-foreground">
                    {citation.page_numbers.length > 0
                      ? `Page${citation.page_numbers.length > 1 ? "s" : ""} ${citation.page_numbers.join(", ")}`
                      : "Page not recorded"}
                    {citation.chunk_id ? ` · Chunk ${truncateId(citation.chunk_id)}` : ""}
                  </span>
                </span>
                <ChevronDown
                  className={cn(
                    "size-3.5 shrink-0 text-muted-foreground transition-transform",
                    isOpen && "rotate-180",
                  )}
                />
              </button>

              {isOpen && (
                <div className="mb-1 ms-7 rounded-md border border-border bg-background px-2.5 py-2 text-[11px] text-muted-foreground">
                  <p className="flex items-center gap-1.5">
                    <FileText className="size-3" />
                    <span className="truncate">
                      {name ?? (citation.document_id ? `Document ${citation.document_id}` : "Unknown document")}
                    </span>
                  </p>
                  <dl className="mt-1.5 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
                    <dt className="font-medium">Pages</dt>
                    <dd>
                      {citation.page_numbers.length > 0
                        ? citation.page_numbers.join(", ")
                        : "Not recorded"}
                    </dd>
                    {citation.document_id && (
                      <>
                        <dt className="font-medium">Document ID</dt>
                        <dd className="truncate">{citation.document_id}</dd>
                      </>
                    )}
                    {citation.chunk_id && (
                      <>
                        <dt className="font-medium">Chunk ID</dt>
                        <dd className="truncate">{citation.chunk_id}</dd>
                      </>
                    )}
                  </dl>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
