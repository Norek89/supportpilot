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

export type ConversationStatus = "bot" | "waiting_for_human" | "human" | "closed";
export type TicketStatus = "open" | "pending" | "resolved";

export interface TicketBrief {
  id: string;
  number: number;
  status: TicketStatus;
  subject: string;
}

export interface InboxConversation {
  id: string;
  status: ConversationStatus;
  handover_reason: string | null;
  assigned_user_id: string | null;
  assignee_name: string | null;
  started_at: string;
  last_message_at: string;
  preview: string | null;
  preview_sender: string | null;
  ticket: TicketBrief | null;
}

export interface InboxMessage {
  id: string;
  sender: "visitor" | "bot" | "operator" | "system";
  content: string;
  created_at: string | null;
  handover: boolean;
  sources: { title: string; page: number | null; score?: number }[];
  author_name?: string | null;
}

export interface TicketNote {
  id: string;
  content: string;
  author_name: string | null;
  created_at: string;
}

export interface Ticket {
  id: string;
  number: number;
  status: TicketStatus;
  subject: string;
  reason: string;
  assignee_id: string | null;
  assignee_name: string | null;
  conversation_id: string;
  conversation_status?: ConversationStatus | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  notes: TicketNote[];
}

export interface ConversationDetail {
  conversation: InboxConversation;
  messages: InboxMessage[];
  ticket: Ticket | null;
}

// --- dashboard ---------------------------------------------------------------------------

export interface DailyPoint {
  day: string;
  conversations: number;
  handed_over: number;
}

export interface DashboardStats {
  period_days: number;
  conversations: number;
  automated: number;
  handed_over: number;
  resolution_rate: number | null;
  bot_answers: number;
  knowledge_gaps: number;
  open_tickets: number;
  waiting: number;
  first_response_median_seconds: number | null;
  handover_reasons: Record<string, number>;
  daily: DailyPoint[];
}

export interface KnowledgeGap {
  id: string;
  question: string;
  reason: string;
  occurrences: number;
  last_asked_at: string;
}

// --- platform administration -----------------------------------------------------------

export type CompanyStatus = "active" | "deactivated";

export interface CompanyUsage {
  id: string;
  name: string;
  slug: string;
  status: CompanyStatus;
  created_at: string;
  deactivated_at: string | null;
  deletion_scheduled_for: string | null;
  plan: PlanId | null;
  subscription_status: SubscriptionStatus | null;
  trial_ends_at: string | null;
  active_users: number;
  conversations_30d: number;
  bot_answers_30d: number;
  tokens_30d: number;
  documents: number;
  storage_bytes: number;
  last_activity_at: string | null;
}

export interface CompanyDetail {
  company: CompanyUsage;
  admins: { name: string | null; email: string; last_login_at: string | null }[];
  audit: { action: string; created_at: string }[];
}

export interface PlatformOverview {
  companies: number;
  active_companies: number;
  conversations_30d: number;
  bot_answers_30d: number;
  tokens_30d: number;
  storage_bytes: number;
  mrr_cents: number;
}

// --- billing -------------------------------------------------------------------------------

export type PlanId = "trial" | "starter" | "business" | "pro" | "unlimited";
export type SubscriptionStatus = "trialing" | "active" | "past_due" | "canceled";

export interface PlanLimits {
  conversations_per_month: number | null;
  documents: number | null;
  users: number | null;
}

export interface BillingStatus {
  enabled: boolean;
  plan: PlanId;
  status: SubscriptionStatus | null;
  active: boolean;
  reason: "trial_expired" | "payment_overdue" | "canceled" | "no_subscription" | null;
  trial_ends_at: string | null;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  has_billing_account: boolean;
  limits: PlanLimits;
  usage: { conversations_this_month: number; documents: number; users: number };
  plans: { id: PlanId; monthly_price_cents: number; limits: PlanLimits }[];
}
