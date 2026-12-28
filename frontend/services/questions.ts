import { api } from "@/services/api";
import type { QuestionResponse } from "@/types/api";

export interface AskQuestionPayload {
  question: string;
  conversation_id?: string | null;
  professional_profile_id?: string | null;
  include_citations?: boolean;
}

/**
 * Ask a document-grounded question.
 *
 * The backend persists both the user question and the assistant answer
 * when `conversation_id` is provided, so the caller does not need to write
 * messages separately.
 *
 * Note: the endpoint does not accept files. Documents must be uploaded and
 * indexed through the documents endpoint first (retrieval is tenant scoped).
 */
export async function askQuestion(
  tenantId: string,
  payload: AskQuestionPayload,
): Promise<QuestionResponse> {
  const { data } = await api.post<QuestionResponse>(
    `/tenants/${tenantId}/questions`,
    {
      include_citations: false,
      ...payload,
      conversation_id: payload.conversation_id ?? null,
      professional_profile_id: payload.professional_profile_id ?? null,
    },
    { timeout: 180_000 },
  );
  return data;
}
