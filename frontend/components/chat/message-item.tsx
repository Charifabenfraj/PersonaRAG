"use client";

import { useEffect, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertTriangle,
  Check,
  Copy,
  Info,
  Loader2,
  RefreshCw,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";

import { CitationList } from "@/components/citations/citation-list";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { ChatMessage } from "@/hooks/use-chat";
import type { FeedbackValue } from "@/lib/feedback";
import { cn } from "cn";

interface MessageItemProps {
  message: ChatMessage;
  tenantId: string | null;
  isLastAssistant: boolean;
  sending: boolean;
  feedback?: FeedbackValue | null;
  onFeedback?: (content: string, value: FeedbackValue) => void;
  onRegenerate?: () => void;
  onRetry?: () => void;
}

function CopyButton({ content, label = "Copy" }: { content: string; label?: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  }

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          variant="ghost"
          size="icon-xs"
          className="text-muted-foreground"
          onClick={copy}
          aria-label={label}
        >
          {copied ? <Check /> : <Copy />}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{copied ? "Copied" : label}</TooltipContent>
    </Tooltip>
  );
}

function FeedbackButton({
  value,
  active,
  onClick,
}: {
  value: "up" | "down";
  active: boolean;
  onClick: () => void;
}) {
  const Icon = value === "up" ? ThumbsUp : ThumbsDown;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          variant="ghost"
          size="icon-xs"
          className={cn(
            "text-muted-foreground",
            active && "text-primary hover:text-primary",
          )}
          onClick={onClick}
          aria-label={value === "up" ? "Good response" : "Bad response"}
          aria-pressed={active}
        >
          <Icon />
        </Button>
      </TooltipTrigger>
      <TooltipContent>
        {value === "up" ? "Good response" : "Needs improvement"}
      </TooltipContent>
    </Tooltip>
  );
}

export function MessageItem({
  message,
  tenantId,
  isLastAssistant,
  sending,
  feedback,
  onFeedback,
  onRegenerate,
  onRetry,
}: MessageItemProps) {
  const [showSources, setShowSources] = useState(true);

  useEffect(() => {
    setShowSources(true);
  }, [message.id]);

  if (message.role === "user") {
    return (
      <div className="flex flex-col items-end gap-1.5">
        <div
          className={cn(
            "max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-4 py-2.5 text-sm whitespace-pre-wrap text-primary-foreground shadow-sm",
            message.status === "pending" && "opacity-70",
            message.status === "error" && "border border-destructive/60",
          )}
        >
          {message.content}
        </div>

        {message.status === "pending" && (
          <span className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
            <Loader2 className="size-3 animate-spin" />
            Sending…
          </span>
        )}

        {message.status === "error" && (
          <div className="flex max-w-[85%] flex-col items-end gap-1.5">
            <span className="flex items-start gap-1.5 text-[11px] text-destructive">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
              {message.error ?? "Message failed to send."}
            </span>
            {onRetry && (
              <Button variant="outline" size="sm" onClick={onRetry}>
                <RefreshCw />
                Retry
              </Button>
            )}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="flex gap-3">
      <span
        aria-hidden
        className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground"
      >
        <svg viewBox="0 0 24 24" fill="none" className="size-4">
          <path d="M12 3.5 20 8l-8 4.5L4 8l8-4.5Z" fill="currentColor" opacity="0.95" />
          <path
            d="M4.6 12.2 12 16.4l7.4-4.2"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            opacity="0.7"
          />
        </svg>
      </span>

      <div className="min-w-0 flex-1">
        <div className="rounded-2xl rounded-tl-sm border border-border bg-card px-4 py-3">
          <div className="markdown text-foreground">
            <Markdown remarkPlugins={[remarkGfm]}>{message.content}</Markdown>
          </div>

          {message.answerStatus === "insufficient_information" && (
            <p className="mt-3 flex items-start gap-1.5 rounded-md border border-border bg-muted px-2.5 py-1.5 text-xs text-muted-foreground">
              <Info className="mt-0.5 size-3.5 shrink-0" />
              The indexed documents did not contain enough information to
              answer this question confidently.
            </p>
          )}
        </div>

        {message.citations && message.citations.length > 0 && showSources && (
          <CitationList citations={message.citations} tenantId={tenantId} />
        )}

        <div className="mt-1 flex items-center gap-0.5">
          <CopyButton content={message.content} />

          {isLastAssistant && (
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon-xs"
                  className="text-muted-foreground"
                  onClick={onRegenerate}
                  disabled={sending}
                  aria-label="Regenerate response"
                >
                  <RefreshCw className={cn(sending && "animate-spin")} />
                </Button>
              </TooltipTrigger>
              <TooltipContent>Regenerate response</TooltipContent>
            </Tooltip>
          )}

          {isLastAssistant && onFeedback && (
            <>
              <span className="mx-1 h-3 w-px bg-border" />
              <FeedbackButton
                value="up"
                active={feedback === "up"}
                onClick={() => onFeedback(message.content, "up")}
              />
              <FeedbackButton
                value="down"
                active={feedback === "down"}
                onClick={() => onFeedback(message.content, "down")}
              />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
