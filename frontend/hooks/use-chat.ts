"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { useConversations } from "@/contexts/conversations-context";
import { useWorkspace } from "@/contexts/workspace-context";
import { readCitationCache, writeCitationCache } from "@/lib/citations";
import { getApiErrorMessage } from "@/services/api";
import {
  addConversationMessage,
  createConversation,
  getConversation,
} from "@/services/conversations";
import { askQuestion } from "@/services/questions";
import type { Citation } from "@/types/api";

export type ChatMessageStatus = "complete" | "pending" | "error";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  status: ChatMessageStatus;
  citations?: Citation[];
  answerStatus?: string;
  error?: string;
}

function messageId(prefix: string): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export function useChat() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { current } = useWorkspace();
  const { upsert, setSelectedId } = useConversations();

  const tenantId = current?.tenant_id ?? null;

  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sending, setSending] = useState(false);
  const [loadingConversation, setLoadingConversation] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [sendError, setSendError] = useState<string | null>(null);
  const [title, setTitle] = useState<string | null>(null);

  const paramId = searchParams.get("c");
  const loadedRef = useRef<string | null>(null);

  useEffect(() => {
    if (!tenantId) return;

    if (paramId === conversationId) {
      loadedRef.current = paramId;
      return;
    }

    if (!paramId) {
      loadedRef.current = null;
      setConversationId(null);
      setMessages([]);
      setTitle(null);
      setLoadError(null);
      setSendError(null);
      setSelectedId(null);
      return;
    }

    let cancelled = false;
    setLoadingConversation(true);
    setLoadError(null);

    getConversation(tenantId, paramId)
      .then((conversation) => {
        if (cancelled) return;

        const cache = readCitationCache(tenantId, conversation.id);
        const byContent = new Map(cache.map((entry) => [entry.content, entry.citations]));

        const loaded: ChatMessage[] = conversation.messages.map((message, index) => ({
          id: `${conversation.id}-${index}`,
          role: message.role,
          content: message.content,
          createdAt: message.created_at,
          status: "complete",
          ...(message.role === "assistant" && byContent.has(message.content)
            ? { citations: byContent.get(message.content) }
            : {}),
        }));

        setConversationId(conversation.id);
        setMessages(loaded);
        setTitle(conversation.title);
        setSelectedId(conversation.id);
        setSendError(null);
        loadedRef.current = conversation.id;
      })
      .catch((error) => {
        if (cancelled) return;
        setLoadError(getApiErrorMessage(error));
        setMessages([]);
        setConversationId(null);
        setTitle(null);
        loadedRef.current = null;
      })
      .finally(() => {
        if (!cancelled) setLoadingConversation(false);
      });

    return () => {
      cancelled = true;
    };
  }, [tenantId, paramId, conversationId, setSelectedId]);

  const send = useCallback(
    async (text: string): Promise<boolean> => {
      if (!tenantId) return false;

      const question = text.trim();
      if (!question || sending) return false;

      setSending(true);
      setSendError(null);

      try {
        let activeConversationId = conversationId;

        if (!activeConversationId) {
          const titleText =
            question.length > 80 ? `${question.slice(0, 77)}…` : question;
          const created = await createConversation(tenantId, titleText);
          activeConversationId = created.id;
          setConversationId(created.id);
          setTitle(created.title);
          upsert(created);
          setSelectedId(created.id);
          loadedRef.current = created.id;
          router.replace(`/chat?c=${created.id}`, { scroll: false });
        }

        const userMessage: ChatMessage = {
          id: messageId("user"),
          role: "user",
          content: question,
          createdAt: new Date().toISOString(),
          status: "pending",
        };
        setMessages((prev) => [...prev, userMessage]);

        const result = await askQuestion(tenantId, {
          question,
          conversation_id: activeConversationId,
          include_citations: false,
        });

        const assistantMessage: ChatMessage = {
          id: messageId("assistant"),
          role: "assistant",
          content: result.answer,
          createdAt: new Date().toISOString(),
          status: "complete",
          citations: result.citations,
          answerStatus: result.status,
        };

        setMessages((prev) => [...prev, assistantMessage]);

        writeCitationCache(tenantId, activeConversationId, {
          content: result.answer,
          citations: result.citations,
        });

        getConversation(tenantId, activeConversationId)
          .then(upsert)
          .catch(() => undefined);

        return true;
      } catch (error) {
        const message = getApiErrorMessage(error);
        setSendError(message);
        setMessages((prev) =>
          prev.map((item) =>
            item.status === "pending"
              ? { ...item, status: "error", error: message }
              : item,
          ),
        );
        return false;
      } finally {
        setSending(false);
      }
    },
    [tenantId, conversationId, sending, upsert, setSelectedId, router],
  );

  const retryFailed = useCallback(async (): Promise<boolean> => {
    const failedIndex = messages.findIndex((item) => item.status === "error");
    if (failedIndex === -1) return false;

    const content = messages[failedIndex].content;
    setMessages((prev) => prev.filter((_, index) => index !== failedIndex));
    return send(content);
  }, [messages, send]);

  const regenerate = useCallback(async (): Promise<boolean> => {
    if (!tenantId || sending) return false;

    let userContent: string | null = null;
    for (let i = messages.length - 1; i >= 0; i -= 1) {
      if (messages[i].role === "user") {
        userContent = messages[i].content;
        break;
      }
    }

    const lastAssistantIndex = messages.findLastIndex(
      (item) => item.role === "assistant",
    );

    if (!userContent || lastAssistantIndex === -1 || !conversationId) {
      return false;
    }

    setSending(true);
    setSendError(null);

    try {
      const result = await askQuestion(tenantId, {
        question: userContent,
        conversation_id: null,
        include_citations: false,
      });

      const replacement: ChatMessage = {
        id: messageId("assistant"),
        role: "assistant",
        content: result.answer,
        createdAt: new Date().toISOString(),
        status: "complete",
        citations: result.citations,
        answerStatus: result.status,
      };

      setMessages((prev) =>
        prev.map((item, index) => (index === lastAssistantIndex ? replacement : item)),
      );

      writeCitationCache(tenantId, conversationId, {
        content: result.answer,
        citations: result.citations,
      });

      await addConversationMessage(tenantId, conversationId, {
        role: "assistant",
        content: result.answer,
      })
        .then(upsert)
        .catch(() => undefined);

      return true;
    } catch (error) {
      setSendError(getApiErrorMessage(error));
      return false;
    } finally {
      setSending(false);
    }
  }, [tenantId, sending, messages, conversationId, upsert]);

  const reset = useCallback(() => {
    if (conversationId) {
      router.push(pathname);
    }
    setConversationId(null);
    setMessages([]);
    setTitle(null);
    setSendError(null);
    setLoadError(null);
    setSelectedId(null);
    loadedRef.current = null;
  }, [conversationId, router, pathname, setSelectedId]);

  const startNewChat = useCallback(() => {
    router.push("/chat");
  }, [router]);

  return {
    tenantId,
    conversationId,
    title,
    messages,
    sending,
    loadingConversation,
    loadError,
    sendError,
    send,
    retryFailed,
    regenerate,
    startNewChat,
    reset,
  };
}
