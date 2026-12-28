"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { formatDistanceToNow } from "date-fns";
import {
  Loader2,
  MessageSquare,
  MoreHorizontal,
  Search,
  Trash2,
} from "lucide-react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { useConversations } from "@/contexts/conversations-context";
import { useWorkspace } from "@/contexts/workspace-context";
import { getApiErrorMessage } from "@/services/api";
import { deleteConversation } from "@/services/conversations";
import type { ConversationPublic } from "@/types/api";
import { cn } from "cn";

interface ConversationListProps {
  collapsed?: boolean;
  onNavigate?: () => void;
}

type Group = { label: string; items: ConversationPublic[] };

function startOfDay(date: Date): number {
  const copy = new Date(date);
  copy.setHours(0, 0, 0, 0);
  return copy.getTime();
}

function groupConversations(conversations: ConversationPublic[]): Group[] {
  const now = Date.now();
  const today = startOfDay(new Date(now));
  const yesterday = today - 86_400_000;
  const week = today - 7 * 86_400_000;

  const groups: Group[] = [
    { label: "Today", items: [] },
    { label: "Yesterday", items: [] },
    { label: "Previous 7 days", items: [] },
    { label: "Older", items: [] },
  ];

  for (const conversation of conversations) {
    const updated = new Date(conversation.updated_at).getTime();

    if (updated >= today) groups[0].items.push(conversation);
    else if (updated >= yesterday) groups[1].items.push(conversation);
    else if (updated >= week) groups[2].items.push(conversation);
    else groups[3].items.push(conversation);
  }

  return groups.filter((group) => group.items.length > 0);
}

export function ConversationList({ collapsed = false, onNavigate }: ConversationListProps) {
  const router = useRouter();
  const { conversations, status, error, selectedId, remove } = useConversations();
  const { current } = useWorkspace();

  const [query, setQuery] = useState("");
  const [pendingDelete, setPendingDelete] = useState<ConversationPublic | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return conversations;
    return conversations.filter((conversation) =>
      conversation.title.toLowerCase().includes(needle),
    );
  }, [conversations, query]);

  const groups = useMemo(() => groupConversations(filtered), [filtered]);

  async function confirmDelete() {
    if (!pendingDelete || !current) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteConversation(current.tenant_id, pendingDelete.id);
      remove(pendingDelete.id);
      if (selectedId === pendingDelete.id) {
        // The open conversation was removed; start a new one.
        router.push("/chat");
      }
      setPendingDelete(null);
    } catch (err) {
      setDeleteError(getApiErrorMessage(err));
    } finally {
      setDeleting(false);
    }
  }

  if (collapsed) return null;

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div className="relative px-1">
        <Search className="pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-muted-foreground" />
        <Input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search conversations"
          className="h-8 bg-sidebar pl-8 text-sm"
          aria-label="Search conversations"
        />
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto scrollbar-thin">
        {status === "loading" && conversations.length === 0 && (
          <div className="flex items-center gap-2 px-2 py-3 text-xs text-muted-foreground">
            <Loader2 className="size-3.5 animate-spin" />
            Loading conversations…
          </div>
        )}

        {status === "error" && (
          <p className="px-2 py-3 text-xs text-destructive">{error}</p>
        )}

        {status !== "loading" && filtered.length === 0 && (
          <p className="px-2 py-3 text-xs text-muted-foreground">
            {query ? "No matching conversations." : "No conversations yet."}
          </p>
        )}

        {groups.map((group) => (
          <div key={group.label} className="mb-3">
            <p className="px-2 pb-1 pt-1.5 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">
              {group.label}
            </p>
            <ul className="space-y-0.5">
              {group.items.map((conversation) => {
                const active = selectedId === conversation.id;

                return (
                  <li key={conversation.id} className="group/item relative">
                    <button
                      type="button"
                      onClick={() => {
                        router.push(`/chat?c=${conversation.id}`);
                        onNavigate?.();
                      }}
                      className={cn(
                        "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm text-sidebar-foreground/90 transition-colors hover:bg-sidebar-accent",
                        active && "bg-sidebar-accent text-sidebar-accent-foreground",
                      )}
                      title={conversation.title}
                    >
                      <MessageSquare className="size-3.5 shrink-0 text-muted-foreground" />
                      <span className="min-w-0 flex-1 truncate">
                        {conversation.title}
                      </span>
                      <span className="hidden shrink-0 text-[10px] text-muted-foreground group-hover/item:hidden sm:block">
                        {formatDistanceToNow(new Date(conversation.updated_at), {
                          addSuffix: false,
                        })}
                      </span>
                    </button>

                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button
                          variant="ghost"
                          size="icon-xs"
                          className="absolute top-1/2 right-1 hidden -translate-y-1/2 text-muted-foreground group-hover/item:flex"
                          aria-label={`Actions for ${conversation.title}`}
                        >
                          <MoreHorizontal />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end" className="w-40">
                        <DropdownMenuItem
                          variant="destructive"
                          onSelect={() => setPendingDelete(conversation)}
                        >
                          <Trash2 />
                          Delete
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>

      <AlertDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => {
          if (!open) setPendingDelete(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete conversation?</AlertDialogTitle>
            <AlertDialogDescription>
              “{pendingDelete?.title}” and its messages will be permanently
              removed from this workspace.
              {deleteError && (
                <span className="mt-2 block text-destructive">{deleteError}</span>
              )}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deleting}>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={(event) => {
                event.preventDefault();
                void confirmDelete();
              }}
              disabled={deleting}
              className="bg-destructive text-white hover:bg-destructive/90"
            >
              {deleting && <Loader2 className="animate-spin" />}
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
