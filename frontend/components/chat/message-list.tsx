"use client";

import { useEffect, useRef } from "react";

import { MessageItem } from "@/components/chat/message-item";
import { TypingIndicator } from "@/components/chat/typing-indicator";
import { Skeleton } from "@/components/ui/skeleton";
import type { ChatMessage } from "@/hooks/use-chat";
import type { FeedbackValue } from "@/lib/feedback";
import { cn } from "cn";

interface MessageListProps {
  messages: ChatMessage[];
  sending: boolean;
  loading: boolean;
  tenantId: string | null;
  feedbackByContent: Record<string, FeedbackValue>;
  onFeedback: (content: string, value: FeedbackValue) => void;
  onRegenerate: () => void;
  onRetry: () => void;
  className?: string;
}

export function MessageList({
  messages,
  sending,
  loading,
  tenantId,
  feedbackByContent,
  onFeedback,
  onRegenerate,
  onRetry,
  className,
}: MessageListProps) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const lastAssistantId = [...messages]
    .reverse()
    .find((message) => message.role === "assistant")?.id;

  useEffect(() => {
    const container = scrollRef.current;
    if (!container) return;
    container.scrollTo({ top: container.scrollHeight, behavior: "smooth" });
  }, [messages.length, sending]);

  const hasFailed = messages.some((message) => message.status === "error");
  const waitingForAnswer =
    sending && messages[messages.length - 1]?.role === "user";

  return (
    <div
      ref={scrollRef}
      className={cn("min-h-0 flex-1 overflow-y-auto scrollbar-thin", className)}
    >
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-6 sm:px-6">
        {loading && messages.length === 0 && (
          <div className="space-y-4">
            <Skeleton className="h-16 w-2/3 rounded-2xl rounded-tr-sm ms-auto" />
            <div className="flex gap-3">
              <Skeleton className="size-7 rounded-lg" />
              <Skeleton className="h-24 flex-1 rounded-2xl" />
            </div>
            <div className="flex gap-3">
              <Skeleton className="size-7 rounded-lg" />
              <Skeleton className="h-16 flex-1 rounded-2xl" />
            </div>
          </div>
        )}

        {messages.map((message) => (
          <MessageItem
            key={message.id}
            message={message}
            tenantId={tenantId}
            isLastAssistant={message.id === lastAssistantId}
            sending={sending}
            feedback={
              message.role === "assistant"
                ? (feedbackByContent[message.content] ?? null)
                : undefined
            }
            onFeedback={
              message.role === "assistant" && lastAssistantId === message.id
                ? onFeedback
                : undefined
            }
            onRegenerate={
              message.id === lastAssistantId ? onRegenerate : undefined
            }
            onRetry={message.status === "error" ? onRetry : undefined}
          />
        ))}

        {waitingForAnswer && <TypingIndicator />}

        {!sending && hasFailed && messages.length > 0 && (
          <p className="text-center text-xs text-muted-foreground">
            The last message failed. Use retry to send it again.
          </p>
        )}
      </div>
    </div>
  );
}
