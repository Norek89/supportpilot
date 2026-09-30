export type UserRole = "company_admin" | "operator";

export interface Company {
  id: string;
  name: string;
  slug: string;
  default_locale: "de" | "en";
}

export interface User {
  id: string;
  email: string;
  full_name: string | null;
  role: UserRole;
  is_active: boolean;
  is_email_verified: boolean;
}

export interface Me extends User {
  company: Company;
}

export interface PlatformAdmin {
  id: string;
  email: string;
  full_name: string | null;
}

export type IndexStatus = "pending" | "processing" | "ready" | "failed";

export interface KnowledgeDocument {
  id: string;
  title: string;
  doc_type: "pdf" | "text";
  original_filename: string;
  size_bytes: number;
  status: IndexStatus;
  error_code: string | null;
  page_count: number | null;
  chunk_count: number;
  created_at: string;
  indexed_at: string | null;
}

export interface FaqItem {
  id: string;
  question: string;
  answer: string;
  is_active: boolean;
  status: IndexStatus;
  updated_at: string;
}

export type HandoverReason =
  "no_knowledge" | "low_score" | "model_declined" | "model_refused" | "service_unavailable";

export interface AnswerSource {
  title: string;
  page: number | null;
  score: number;
  snippet: string;
  document_id: string | null;
  faq_item_id: string | null;
}

export interface AnswerPreview {
  status: "answered" | "handover";
  answer: string | null;
  reason: HandoverReason | null;
  top_score: number | null;
  threshold: number;
  model: string | null;
  sources: AnswerSource[];
}

export interface AISettings {
  retrieval_threshold: number;
  retrieval_threshold_override: number | null;
  default_retrieval_threshold: number;
  llm_model: string;
  llm_model_override: string | null;
  allowed_llm_models: string[];
}

export interface WidgetChannel {
  public_key: string;
  is_enabled: boolean;
  allowed_origins: string[];
  settings: {
    title: string;
    greeting: string;
    color: string;
    position: "right" | "left";
    privacy_url: string | null;
  };
}
