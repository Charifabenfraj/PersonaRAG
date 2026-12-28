"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";

import { MessageList } from "@/components/chat/message-list";
import { Composer } from "@/components/chat/composer";
import { Welcome } from "@/components/chat/welcome";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useChat } from "@/hooks/use-chat";
import { useAttachments } from "@/hooks/use-attachments";
import { useConversations } from "@/contexts/conversations-context";
import { useWorkspace } from "@/contexts/workspace-context";
import { writeFeedback, readStoredFeedback, feedbackKey, type FeedbackValue } from "@/lib/feedback";

function ChatSkeleton() {
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 px-4 py-6 sm:px-6">
      <Skeleton className="h-20 w-3/4 rounded-2xl" />
      <Skeleton className="h-28 w-full rounded-2xl" />
      <Skeleton className="h-24 w-5/6 rounded-2xl" />
    </div>
  );
}

function ChatView() {
  const { current, setHeaderTitle } = useWorkspace();
  const { refresh: refreshConversations } = useConversations();
  const tenantId = current?.tenant_id ?? null;

  const chat = useChat();
  const {
    attachments,
    busy: attachmentsBusy,
    addFiles,
    addExistingDocuments,
    removeAttachment,
    clear: clearAttachments,
  } = useAttachments(tenantId);

  const [input, setInput] = useState("");
  const [feedbackByContent, setFeedbackByContent] = useState<
    Record<string, FeedbackValue>
  >({});

  useEffect(() => {
    setHeaderTitle(chat.title ?? "New chat");
  }, [chat.title, setHeaderTitle]);

  useEffect(() => {
    if (!tenantId || !chat.conversationId) {
      setFeedbackByContent({});
      return;
    }

    try {
      const stored = readStoredFeedback(tenantId);
      const scoped: Record<string, FeedbackValue> = {};
      for (const message of chat.messages) {
        if (message.role !== "assistant") continue;
        const value =
          stored[feedbackKey(chat.conversationId, message.content)];
        if (value) scoped[message.content] = value;
      }
      setFeedbackByContent(scoped);
    } catch {
      setFeedbackByContent({});
    }
  }, [tenantId, chat.conversationId, chat.messages]);

  const handleFeedback = useCallback(
    (content: string, value: FeedbackValue) => {
      if (!tenantId || !chat.conversationId) return;
      writeFeedback(tenantId, chat.conversationId, content, value);
      setFeedbackByContent((prev) => {
        const next = { ...prev };
        if (next[content] === value) delete next[content];
        else next[content] = value;
        return next;
      });
    },
    [tenantId, chat.conversationId],
  );

  const handleSend = useCallback(async () => {
    const text = input.trim();
    if (!text || chat.sending || attachmentsBusy) return;

    setInput("");
    const ok = await chat.send(text);
    if (ok) {
      clearAttachments();
      void refreshConversations();
    }
  }, [input, chat, attachmentsBusy, clearAttachments, refreshConversations]);

  const selectedDocumentIds = useMemo(() => {
    const ids = new Set<string>();
    for (const attachment of attachments) {
      if (attachment.documentId && attachment.status === "ready") {
        ids.add(attachment.documentId);
      }
    }
    return ids;
  }, [attachments]);

  const isEmpty = chat.messages.length === 0 && !chat.loadingConversation;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
        {isEmpty ? (
          <div className="h-full overflow-y-auto scrollbar-thin">
            <Welcome
              onSuggestion={(text) => {
                setInput(text);
              }}
            />
          </div>
        ) : (
          <MessageList
            messages={chat.messages}
            sending={chat.sending}
            loading={chat.loadingConversation}
            tenantId={tenantId}
            feedbackByContent={feedbackByContent}
            onFeedback={handleFeedback}
            onRegenerate={() => void chat.regenerate()}
            onRetry={() => void chat.retryFailed()}
          />
        )}
      </div>

      <footer className="shrink-0 border-t border-border bg-background px-3 pt-3 pb-4 sm:px-6">
        <div className="mx-auto w-full max-w-3xl">
          {chat.loadError && (
            <Alert variant="destructive" className="mb-2">
              <AlertTitle>Could not open this conversation</AlertTitle>
              <AlertDescription className="flex items-center justify-between gap-2">
                <span>{chat.loadError}</span>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => window.location.reload()}
                >
                  <RefreshCw />
                  Reload
                </Button>
              </AlertDescription>
            </Alert>
          )}

          {chat.sendError && (
            <Alert variant="destructive" className="mb-2">
              <AlertTitle>Could not generate an answer</AlertTitle>
              <AlertDescription>{chat.sendError}</AlertDescription>
            </Alert>
          )}

          <Composer
            value={input}
            onChange={setInput}
            onSend={() => void handleSend()}
            sending={chat.sending}
            tenantId={tenantId}
            attachments={attachments}
            attachmentsBusy={attachmentsBusy}
            onFiles={(files) => void addFiles(files)}
            onRemoveAttachment={removeAttachment}
            onPickDocuments={addExistingDocuments}
            selectedDocumentIds={selectedDocumentIds}
          />
        </div>
      </footer>
    </div>
  );
}

export default function ChatPage() {
  return (
    <Suspense fallback={<ChatSkeleton />}>
      <ChatView />
    </Suspense>
  );
}
