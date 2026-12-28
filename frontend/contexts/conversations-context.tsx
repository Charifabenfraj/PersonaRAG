"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { useWorkspace } from "@/contexts/workspace-context";
import * as conversationsService from "@/services/conversations";
import { getApiErrorMessage } from "@/services/api";
import type { ConversationPublic } from "@/types/api";

interface ConversationsContextValue {
  status: "idle" | "loading" | "ready" | "error";
  conversations: ConversationPublic[];
  selectedId: string | null;
  error: string | null;
  setSelectedId: (id: string | null) => void;
  refresh: () => Promise<void>;
  upsert: (conversation: ConversationPublic) => void;
  remove: (conversationId: string) => void;
}

const ConversationsContext = createContext<ConversationsContextValue | null>(null);

export function ConversationsProvider({ children }: { children: React.ReactNode }) {
  const { current, status: workspaceStatus } = useWorkspace();
  const tenantId = current?.tenant_id ?? null;

  const [status, setStatus] = useState<"idle" | "loading" | "ready" | "error">("idle");
  const [conversations, setConversations] = useState<ConversationPublic[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!tenantId) {
      setConversations([]);
      setStatus("idle");
      return;
    }

    setStatus((prev) => (prev === "ready" ? prev : "loading"));

    try {
      const list = await conversationsService.listConversations(tenantId);
      setConversations(list);
      setError(null);
      setStatus("ready");
    } catch (err) {
      setError(getApiErrorMessage(err));
      setStatus("error");
    }
  }, [tenantId]);

  useEffect(() => {
    if (workspaceStatus === "ready") {
      void refresh();
    }
  }, [workspaceStatus, refresh]);

  const upsert = useCallback((conversation: ConversationPublic) => {
    setConversations((prev) => {
      const index = prev.findIndex((item) => item.id === conversation.id);
      if (index === -1) return [conversation, ...prev];

      const next = [...prev];
      next[index] = conversation;
      return next;
    });
  }, []);

  const remove = useCallback((conversationId: string) => {
    setConversations((prev) => prev.filter((item) => item.id !== conversationId));
    setSelectedId((prev) => (prev === conversationId ? null : prev));
  }, []);

  const value = useMemo(
    () => ({
      status,
      conversations,
      selectedId,
      error,
      setSelectedId,
      refresh,
      upsert,
      remove,
    }),
    [status, conversations, selectedId, error, refresh, upsert, remove],
  );

  return (
    <ConversationsContext.Provider value={value}>
      {children}
    </ConversationsContext.Provider>
  );
}

export function useConversations(): ConversationsContextValue {
  const context = useContext(ConversationsContext);
  if (!context) {
    throw new Error("useConversations must be used within a ConversationsProvider");
  }
  return context;
}
