"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  FileText,
  MessageSquare,
  Plus,
  RefreshCw,
  Sparkles,
  Upload,
} from "lucide-react";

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
import { Skeleton } from "@/components/ui/skeleton";
import { useConversations } from "@/contexts/conversations-context";
import { useWorkspace } from "@/contexts/workspace-context";
import { formatBytes, formatShortDate } from "@/lib/format";
import { getApiErrorMessage } from "@/services/api";
import { listDocuments } from "@/services/documents";
import type { DocumentPublic } from "@/types/api";

interface StatCardProps {
  label: string;
  value: string;
  hint: string;
  icon: React.ReactNode;
  loading: boolean;
}

function StatCard({ label, value, hint, icon, loading }: StatCardProps) {
  return (
    <Card className="border-border">
      <CardContent className="flex items-start gap-3 px-4 py-4">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
          {icon}
        </span>
        <div className="min-w-0">
          <p className="text-xs text-muted-foreground">{label}</p>
          {loading ? (
            <Skeleton className="mt-1 h-7 w-16" />
          ) : (
            <p className="text-2xl font-semibold tracking-tight">{value}</p>
          )}
          <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
            {hint}
          </p>
        </div>
      </CardContent>
    </Card>
  );
}

export default function DashboardPage() {
  const { current, setHeaderTitle } = useWorkspace();
  const { conversations, status: conversationsStatus } = useConversations();
  const tenantId = current?.tenant_id ?? null;

  const [documents, setDocuments] = useState<DocumentPublic[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
    setHeaderTitle("Dashboard");
  }, [setHeaderTitle]);

  useEffect(() => {
    void load();
  }, [load]);

  const stats = useMemo(() => {
    const processed = documents.filter((d) => d.status === "processed").length;
    const pending = documents.filter(
      (d) => d.status === "processing" || d.status === "uploaded",
    ).length;
    const failed = documents.filter((d) => d.status === "failed").length;
    return { processed, pending, failed };
  }, [documents]);

  const recentConversations = useMemo(
    () =>
      [...conversations]
        .sort(
          (a, b) =>
            new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime(),
        )
        .slice(0, 5),
    [conversations],
  );

  const recentDocuments = useMemo(
    () =>
      [...documents]
        .sort(
          (a, b) =>
            new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
        )
        .slice(0, 5),
    [documents],
  );

  const totalSize = useMemo(
    () => documents.reduce((sum, document) => sum + document.file_size, 0),
    [documents],
  );

  return (
    <div className="min-h-0 flex-1 overflow-y-auto scrollbar-thin animate-in fade-in duration-300">
      <div className="mx-auto w-full max-w-5xl px-4 py-6 sm:px-6">
        <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold tracking-tight">
              {current?.tenant_name ?? "Workspace"}
            </h2>
            <p className="text-sm text-muted-foreground">
              Overview of your documents and conversations.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" asChild>
              <Link href="/documents">
                <Upload />
                My Documents
              </Link>
            </Button>
            <Button size="sm" asChild>
              <Link href="/chat">
                <Plus />
                New chat
              </Link>
            </Button>
          </div>
        </div>

        {error && (
          <Alert variant="destructive" className="mb-4">
            <AlertTitle>Could not load dashboard data</AlertTitle>
            <AlertDescription className="flex items-center justify-between gap-3">
              <span>{error}</span>
              <Button variant="outline" size="sm" onClick={() => void load()}>
                <RefreshCw />
                Retry
              </Button>
            </AlertDescription>
          </Alert>
        )}

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            label="Total documents"
            value={String(documents.length)}
            hint={loading ? "…" : `${formatBytes(totalSize)} stored`}
            icon={<FileText className="size-4.5" />}
            loading={loading}
          />
          <StatCard
            label="Processed documents"
            value={String(stats.processed)}
            hint={
              loading
                ? "…"
                : stats.pending > 0
                  ? `${stats.pending} still indexing`
                  : "All documents indexed"
            }
            icon={<Sparkles className="size-4.5" />}
            loading={loading}
          />
          <StatCard
            label="Total conversations"
            value={String(conversations.length)}
            hint={
              conversationsStatus === "loading"
                ? "…"
                : "In this workspace"
            }
            icon={<MessageSquare className="size-4.5" />}
            loading={conversationsStatus === "loading"}
          />
          <StatCard
            label="Failed documents"
            value={String(stats.failed)}
            hint={stats.failed > 0 ? "Re-upload to retry" : "No failures"}
            icon={<RefreshCw className="size-4.5" />}
            loading={loading}
          />
        </div>

        <div className="mt-5 grid gap-4 lg:grid-cols-2">
          <Card className="border-border">
            <CardHeader className="flex-row items-center justify-between space-y-0">
              <div>
                <CardTitle className="text-sm font-semibold">
                  Recent conversations
                </CardTitle>
                <CardDescription>Continue where you left off</CardDescription>
              </div>
              <Button variant="ghost" size="sm" asChild>
                <Link href="/chat">
                  Open chat
                  <ArrowRight />
                </Link>
              </Button>
            </CardHeader>
            <CardContent>
              {conversationsStatus === "loading" && (
                <div className="space-y-2">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                </div>
              )}

              {conversationsStatus !== "loading" &&
                recentConversations.length === 0 && (
                  <p className="py-6 text-center text-sm text-muted-foreground">
                    No conversations yet. Start your first chat.
                  </p>
                )}

              <ul className="space-y-1.5">
                {recentConversations.map((conversation) => (
                  <li key={conversation.id}>
                    <Link
                      href={`/chat?c=${conversation.id}`}
                      className="flex items-center gap-2.5 rounded-md border border-border px-3 py-2.5 transition-colors hover:border-primary/40 hover:bg-accent/40"
                    >
                      <MessageSquare className="size-4 shrink-0 text-primary" />
                      <span className="min-w-0 flex-1 truncate text-sm">
                        {conversation.title}
                      </span>
                      <span className="shrink-0 text-xs text-muted-foreground">
                        {formatShortDate(conversation.updated_at)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>

          <Card className="border-border">
            <CardHeader className="flex-row items-center justify-between space-y-0">
              <div>
                <CardTitle className="text-sm font-semibold">
                  Recent documents
                </CardTitle>
                <CardDescription>Latest uploads in this workspace</CardDescription>
              </div>
              <Button variant="ghost" size="sm" asChild>
                <Link href="/documents">
                  View all
                  <ArrowRight />
                </Link>
              </Button>
            </CardHeader>
            <CardContent>
              {loading && (
                <div className="space-y-2">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                </div>
              )}

              {!loading && recentDocuments.length === 0 && (
                <div className="flex flex-col items-center gap-2 py-6 text-center">
                  <p className="text-sm text-muted-foreground">
                    No documents uploaded yet.
                  </p>
                  <Button variant="outline" size="sm" asChild>
                    <Link href="/documents">
                      <Upload />
                      Upload a document
                    </Link>
                  </Button>
                </div>
              )}

              <ul className="space-y-1.5">
                {recentDocuments.map((document) => (
                  <li key={document.id}>
                    <Link
                      href="/documents"
                      className="flex items-center gap-2.5 rounded-md border border-border px-3 py-2.5 transition-colors hover:border-primary/40 hover:bg-accent/40"
                    >
                      <FileText className="size-4 shrink-0 text-primary" />
                      <span className="min-w-0 flex-1 truncate text-sm">
                        {document.original_filename}
                      </span>
                      <Badge variant="outline" className="hidden text-[10px] sm:inline-flex">
                        {document.file_type.toUpperCase()}
                      </Badge>
                      <DocumentStatusBadge status={document.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </div>

        <p className="mt-6 text-center text-xs text-muted-foreground">
          Data shown here comes directly from your workspace API.
        </p>
      </div>
    </div>
  );
}
