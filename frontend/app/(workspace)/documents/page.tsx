"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Eye,
  FileText,
  FileSpreadsheet,
  FileType,
  Image as ImageIcon,
  Info,
  Presentation,
  RefreshCw,
  Search,
  Upload,
  Loader2,
} from "lucide-react";

import { DocumentDetailsDialog } from "@/components/documents/document-details-dialog";
import { DocumentStatusBadge } from "@/components/documents/document-status-badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useWorkspace } from "@/contexts/workspace-context";
import { validateFile } from "@/hooks/use-attachments";
import { ALLOWED_FILE_TYPES } from "@/lib/constants";
import { formatBytes, formatShortDate } from "@/lib/format";
import { getApiErrorMessage } from "@/services/api";
import {
  listDocuments,
  openDocumentFile,
  uploadDocument,
  waitForDocumentReady,
} from "@/services/documents";
import type { DocumentPublic, DocumentStatus } from "@/types/api";
import { cn } from "cn";

const TYPE_ICONS: Record<string, typeof FileText> = {
  pdf: FileText,
  docx: FileType,
  pptx: Presentation,
  txt: FileSpreadsheet,
  png: ImageIcon,
  jpg: ImageIcon,
  jpeg: ImageIcon,
  webp: ImageIcon,
  gif: ImageIcon,
};

const STATUS_OPTIONS: Array<{ value: "all" | DocumentStatus; label: string }> = [
  { value: "all", label: "All statuses" },
  { value: "processed", label: "Ready" },
  { value: "processing", label: "Indexing" },
  { value: "uploaded", label: "Queued" },
  { value: "failed", label: "Failed" },
];

export default function DocumentsPage() {
  const { current, setHeaderTitle } = useWorkspace();
  const tenantId = current?.tenant_id ?? null;

  const [documents, setDocuments] = useState<DocumentPublic[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | DocumentStatus>("all");
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [details, setDetails] = useState<DocumentPublic | null>(null);
  const [viewingId, setViewingId] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    if (!tenantId) return;
    try {
      const list = await listDocuments(tenantId, { limit: 100 });
      setDocuments(list);
      setError(null);
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [tenantId]);

  useEffect(() => {
    setHeaderTitle("My Documents");
  }, [setHeaderTitle]);

  useEffect(() => {
    setLoading(true);
    void load();
  }, [load]);

  const hasPending = useMemo(
    () =>
      documents.some(
        (document) => document.status === "uploaded" || document.status === "processing",
      ),
    [documents],
  );

  useEffect(() => {
    if (!hasPending) return;
    const timer = setInterval(() => void load(), 4000);
    return () => clearInterval(timer);
  }, [hasPending, load]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return documents.filter((document) => {
      if (statusFilter !== "all" && document.status !== statusFilter) return false;
      if (!needle) return true;
      return (
        document.original_filename.toLowerCase().includes(needle) ||
        document.file_type.toLowerCase().includes(needle)
      );
    });
  }, [documents, query, statusFilter]);

  async function handleUpload(files: File[]) {
    if (!tenantId || files.length === 0) return;

    setUploadError(null);
    setUploading(true);
    setUploadProgress(0);

    try {
      for (const file of files) {
        const validationError = validateFile(file);
        if (validationError) {
          setUploadError(validationError);
          continue;
        }

        const document = await uploadDocument(tenantId, file, setUploadProgress);
        await waitForDocumentReady(tenantId, document.id, {
          onStatus: (latest) => {
            setDocuments((prev) => {
              const index = prev.findIndex((item) => item.id === latest.id);
              if (index === -1) return [latest, ...prev];
              const next = [...prev];
              next[index] = latest;
              return next;
            });
          },
        });
      }
      await load();
    } catch (err) {
      setUploadError(getApiErrorMessage(err));
    } finally {
      setUploading(false);
      setUploadProgress(0);
    }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto scrollbar-thin animate-in fade-in duration-300">
      <div className="mx-auto w-full max-w-5xl px-4 py-6 sm:px-6">
        <input
          ref={fileInputRef}
          type="file"
          className="hidden"
          accept={ALLOWED_FILE_TYPES}
          multiple
          onChange={(event) => {
            const files = Array.from(event.target.files ?? []);
            void handleUpload(files);
            event.target.value = "";
          }}
        />

        <Card className="border-border">
          <CardHeader className="flex-row items-start justify-between gap-4 space-y-0">
            <div>
              <CardTitle className="text-lg font-semibold tracking-tight">
                My Documents
              </CardTitle>
              <CardDescription>
                {documents.length} document{documents.length === 1 ? "" : "s"} in{" "}
                {current?.tenant_name ?? "this workspace"} · PDF, DOCX, PPTX and
                TXT up to 20 MB
              </CardDescription>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => void load()}
                disabled={loading}
                aria-label="Refresh documents"
              >
                <RefreshCw className={cn(loading && "animate-spin")} />
                <span className="hidden sm:inline">Refresh</span>
              </Button>
              <Button size="sm" onClick={() => fileInputRef.current?.click()}>
                <Upload />
                Upload
              </Button>
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            {uploading && (
              <div className="rounded-lg border border-primary/30 bg-primary/5 px-3 py-2.5 text-xs text-primary">
                <p className="flex items-center gap-2 font-medium">
                  <Loader2 className="size-3.5 animate-spin" />
                  Uploading and indexing your document… ({uploadProgress}%)
                </p>
                <div className="mt-2 h-1 overflow-hidden rounded-full bg-primary/15">
                  <div
                    className="h-full rounded-full bg-primary transition-all"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
              </div>
            )}

            {uploadError && (
              <Alert variant="destructive">
                <AlertTitle>Upload failed</AlertTitle>
                <AlertDescription>{uploadError}</AlertDescription>
              </Alert>
            )}

            {fileError && (
              <Alert variant="destructive">
                <AlertTitle>Could not open the document</AlertTitle>
                <AlertDescription>{fileError}</AlertDescription>
              </Alert>
            )}

            {error && (
              <Alert variant="destructive">
                <AlertTitle>Could not load documents</AlertTitle>
                <AlertDescription className="flex items-center justify-between gap-3">
                  <span>{error}</span>
                  <Button variant="outline" size="sm" onClick={() => void load()}>
                    <RefreshCw />
                    Retry
                  </Button>
                </AlertDescription>
              </Alert>
            )}

            <div className="flex flex-col gap-2 sm:flex-row">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Search documents"
                  className="pl-9"
                  aria-label="Search documents"
                />
              </div>
              <Select
                value={statusFilter}
                onValueChange={(value) =>
                  setStatusFilter(value as "all" | DocumentStatus)
                }
              >
                <SelectTrigger className="w-full sm:w-44" aria-label="Filter by status">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {STATUS_OPTIONS.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {loading && documents.length === 0 && (
              <div className="space-y-2">
                {[0, 1, 2].map((index) => (
                  <div
                    key={index}
                    className="h-14 animate-pulse rounded-lg bg-muted"
                  />
                ))}
              </div>
            )}

            {!loading && documents.length === 0 && (
              <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed border-border px-6 py-12 text-center">
                <span className="flex size-11 items-center justify-center rounded-xl bg-primary/10 text-primary">
                  <FileText className="size-5" />
                </span>
                <div>
                  <p className="text-sm font-medium">No documents yet</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Upload your first document to start asking questions about
                    it.
                  </p>
                </div>
                <Button size="sm" onClick={() => fileInputRef.current?.click()}>
                  <Upload />
                  Upload document
                </Button>
              </div>
            )}

            {documents.length > 0 && filtered.length === 0 && (
              <div className="rounded-lg border border-border px-6 py-10 text-center text-sm text-muted-foreground">
                No documents match your filters.{" "}
                <button
                  type="button"
                  className="font-medium text-primary underline-offset-4 hover:underline"
                  onClick={() => {
                    setQuery("");
                    setStatusFilter("all");
                  }}
                >
                  Clear filters
                </button>
              </div>
            )}

            {filtered.length > 0 && (
              <div className="overflow-x-auto rounded-lg border border-border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Document</TableHead>
                      <TableHead className="hidden sm:table-cell">Size</TableHead>
                      <TableHead className="hidden md:table-cell">Uploaded</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead className="text-right">Actions</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {filtered.map((document) => {
                      const Icon = TYPE_ICONS[document.file_type] ?? FileText;
  async function handleView(document: DocumentPublic) {
    if (!tenantId) return;
    setFileError(null);
    setViewingId(document.id);
    try {
      await openDocumentFile(tenantId, document.id, document.original_filename);
    } catch (err) {
      setFileError(getApiErrorMessage(err));
    } finally {
      setViewingId(null);
    }
  }

  return (
                        <TableRow key={document.id}>
                          <TableCell>
                            <div className="flex items-center gap-2.5">
                              <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary">
                                <Icon className="size-4" />
                              </span>
                              <span className="min-w-0">
                                <span
                                  className="block max-w-[14rem] truncate text-sm font-medium sm:max-w-[20rem]"
                                  title={document.original_filename}
                                >
                                  {document.original_filename}
                                </span>
                                <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                                  <Badge variant="outline" className="text-[10px]">
                                    {document.file_type.toUpperCase()}
                                  </Badge>
                                  <span className="sm:hidden">
                                    {formatBytes(document.file_size)}
                                  </span>
                                </span>
                              </span>
                            </div>
                          </TableCell>
                          <TableCell className="hidden text-sm text-muted-foreground sm:table-cell">
                            {formatBytes(document.file_size)}
                          </TableCell>
                          <TableCell className="hidden text-sm text-muted-foreground md:table-cell">
                            {formatShortDate(document.created_at)}
                          </TableCell>
                          <TableCell>
                            <DocumentStatusBadge status={document.status} />
                          </TableCell>
                          <TableCell className="text-right">
                            <div className="flex items-center justify-end gap-1">
                              <Button
                                variant="ghost"
                                size="icon-sm"
                                onClick={() => setDetails(document)}
                                aria-label={`Details of ${document.original_filename}`}
                                title="Details"
                              >
                                <Info />
                              </Button>
                              <Button
                                variant="ghost"
                                size="icon-sm"
                                onClick={() => void handleView(document)}
                                disabled={viewingId === document.id}
                                aria-label={`View ${document.original_filename}`}
                                title="View document"
                              >
                                {viewingId === document.id ? (
                                  <Loader2 className="animate-spin" />
                                ) : (
                                  <Eye />
                                )}
                              </Button>
                            </div>
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <DocumentDetailsDialog
        document={details}
        open={details !== null}
        onOpenChange={(open) => {
          if (!open) setDetails(null);
        }}
        tenantId={tenantId}
      />
    </div>
  );
}
