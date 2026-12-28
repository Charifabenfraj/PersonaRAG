import { api } from "@/services/api";
import type {
  ConversationMessage,
  ConversationPublic,
} from "@/types/api";

export async function listConversations(
  tenantId: string,
  limit = 50,
): Promise<ConversationPublic[]> {
  const { data } = await api.get<ConversationPublic[]>(
    `/tenants/${tenantId}/conversations`,
    { params: { limit } },
  );
  return data;
}

export async function getConversation(
  tenantId: string,
  conversationId: string,
): Promise<ConversationPublic> {
  const { data } = await api.get<ConversationPublic>(
    `/tenants/${tenantId}/conversations/${conversationId}`,
  );
  return data;
}

export async function createConversation(
  tenantId: string,
  title: string,
): Promise<ConversationPublic> {
  const { data } = await api.post<ConversationPublic>(
    `/tenants/${tenantId}/conversations`,
    { title },
  );
  return data;
}

export async function addConversationMessage(
  tenantId: string,
  conversationId: string,
  message: Pick<ConversationMessage, "role" | "content">,
): Promise<ConversationPublic> {
  const { data } = await api.post<ConversationPublic>(
    `/tenants/${tenantId}/conversations/${conversationId}/messages`,
    message,
  );
  return data;
}

export async function deleteConversation(
  tenantId: string,
  conversationId: string,
): Promise<void> {
  await api.delete(`/tenants/${tenantId}/conversations/${conversationId}`);
}
