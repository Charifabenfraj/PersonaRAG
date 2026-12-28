import { Badge } from "@/components/ui/badge";
import type { DocumentStatus } from "@/types/api";
import { cn } from "cn";

const STYLES: Record<DocumentStatus, { label: string; className: string }> = {
  uploaded: {
    label: "Queued",
    className: "bg-muted text-muted-foreground border-border",
  },
  processing: {
    label: "Indexing",
    className: "bg-primary/10 text-primary border-primary/20",
  },
  processed: {
    label: "Ready",
    className: "bg-emerald-500/10 text-emerald-600 border-emerald-500/20 dark:text-emerald-400",
  },
  failed: {
    label: "Failed",
    className: "bg-destructive/10 text-destructive border-destructive/20",
  },
};

export function DocumentStatusBadge({
  status,
  className,
}: {
  status: DocumentStatus;
  className?: string;
}) {
  const style = STYLES[status] ?? STYLES.uploaded;

  return (
    <Badge variant="outline" className={cn(style.className, className)}>
      {status === "processing" || status === "uploaded" ? (
        <span className="size-1.5 animate-pulse rounded-full bg-current" />
      ) : null}
      {style.label}
    </Badge>
  );
}
