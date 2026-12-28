/**
 * Types mirroring the FastAPI backend response models.
 * Only fields actually returned by the backend are declared.
 */

/* ------------------------------------------------------------------ */
/* Auth                                                                */
/* ------------------------------------------------------------------ */

export interface TokenUser {
  id: string;
  email: string;
  full_name: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: TokenUser;
}

export interface UserPublic {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
  created_at: string;
}

export interface RegisterPayload {
  email: string;
  password: string;
  full_name?: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

/* ------------------------------------------------------------------ */
/* Workspaces (tenants) + memberships                                  */
/* ------------------------------------------------------------------ */

export interface WorkspaceSummary {
  tenant_id: string;
  tenant_name: string;
  slug: string;
  role: string;
}

export interface TenantPublic {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  created_by: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface MembershipPublic {
  id: string;
  user_id: string;
  tenant_id: string;
  role: "owner" | "admin" | "member" | string;
  status: string;
  joined_at: string | null;
  created_at: string;
}

/* ------------------------------------------------------------------ */
/* Conversations                                                       */
/* ------------------------------------------------------------------ */

export type MessageRole = "user" | "assistant";

export interface ConversationMessage {
  role: MessageRole;
  content: string;
  created_at: string;
}

export interface ConversationPublic {
  id: string;
  user_id: string;
  tenant_id: string;
  title: string;
  messages: ConversationMessage[];
  created_at: string;
  updated_at: string;
}

/* ------------------------------------------------------------------ */
/* Documents                                                           */
/* ------------------------------------------------------------------ */

export type DocumentStatus = "uploaded" | "processing" | "processed" | "failed";
export type DocumentFileType =
  | "pdf"
  | "docx"
  | "pptx"
  | "txt"
  | "png"
  | "jpg"
  | "jpeg"
  | "webp"
  | "gif";

export interface DocumentPublic {
  id: string;
  filename: string;
  original_filename: string;
  file_type: DocumentFileType;
  content_type: string;
  file_size: number;
  tenant_id: string;
  uploaded_by: string;
  storage_path: string;
  status: DocumentStatus;
  document_group_id: string | null;
  version: number;
  is_current: boolean;
  previous_version_id: string | null;
  language: string | null;
  page_count: number | null;
  created_at: string;
  updated_at: string;
}

/* ------------------------------------------------------------------ */
/* Questions / answers                                                 */
/* ------------------------------------------------------------------ */

export interface Citation {
  document_id: string;
  page_numbers: number[];
  chunk_id: string;
}

export interface QuestionResponse {
  answer: string;
  citations: Citation[];
  status:
    | "completed"
    | "insufficient_information"
    | "evaluation_required"
    | string;
  overall_score: number;
  faithfulness_score: number;
  relevance_score: number;
  completeness_score: number;
  citation_support_score: number;
  pass_decision: boolean;
  unsupported_claims: string[];
  missing_information: string[];
  recommendations: string[];
  judge_model: string;
  judge_provider: string;
  prompt_version: string;
}

/* ------------------------------------------------------------------ */
/* Professional profile                                                */
/* ------------------------------------------------------------------ */

export interface ProfessionalProfilePublic {
  id: string;
  user_id: string;
  tenant_id: string;
  job_title: string | null;
  domain: string | null;
  experience_years: number | null;
  skills: string[];
  bio: string | null;
  goals: string[];
  created_at: string;
  updated_at: string;
}

export interface ProfessionalProfilePayload {
  job_title: string | null;
  domain: string | null;
  experience_years: number | null;
  skills: string[];
  bio: string | null;
  goals: string[];
}

/* ------------------------------------------------------------------ */
/* Errors                                                              */
/* ------------------------------------------------------------------ */

export interface ApiErrorBody {
  detail?: string | { msg: string }[];
}
