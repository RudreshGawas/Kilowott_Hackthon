export interface Customer {
  id: number;
  woo_customer_id: number;
  email: string | null;
  name: string;
  phone: string | null;
  total_spent: string;
  order_count: number;
  last_order_at: string | null;
  segment: string | null;
  churn_risk: string | null;
  tags: string | null;
}

export interface Order {
  id: number;
  woo_order_id: number;
  customer_id: number | null;
  woo_status: string;
  crm_status: string;
  total: string;
  currency: string;
  tracking_info: string | null;
  woo_modified_at: string | null;
  created_at: string;
}

export interface Communication {
  id: number;
  customer_id: number;
  order_id: number | null;
  subject: string;
  body: string;
  status: string;
  created_by: string;
  approved_by: string | null;
  created_at: string;
  sent_at: string | null;
}

export interface SyncState {
  resource: string;
  last_modified_cursor: string | null;
  last_run_at: string | null;
}

export interface SyncEvent {
  id: number;
  delivery_id: string;
  event_type: string;
  status: string;
  attempts: number;
  error: string | null;
  created_at: string;
  processed_at: string | null;
}

export interface SyncStatus {
  sync_state: SyncState[];
  recent_events: SyncEvent[];
  failed_events: SyncEvent[];
  dead_letters: Array<{
    id: number;
    event_id: string;
    error: string;
    created_at: string;
  }>;
}

export interface Segment {
  id: number;
  name: string;
  description: string | null;
  rule: string | null;
  created_at: string;
}

export interface User {
  id: number;
  email: string;
  role: string;
  store_id: number;
}

export interface Token {
  access_token: string;
  token_type: string;
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface AnalyticsResult {
  customers_processed: number;
  segments?: Record<string, number>;
  risk_distribution?: Record<string, number>;
  campaign_proposals?: {
    winback: Array<{ id: number; name: string; email: string | null; total_spent: number }>;
    welcome: Array<{ id: number; name: string; email: string | null }>;
  };
}

export interface AgentResult {
  reply: {
    subject: string;
    body: string;
    model: string;
  };
  tool_calls: Array<{ tool: string; args: Record<string, unknown>; result_summary: string | null }>;
  data: Record<string, unknown>;
}

export interface NlQueryResult {
  query_type: string;
  count: number;
  results: Record<string, unknown>[];
  parsed_filters: {
    query_type: string;
    filters: Record<string, unknown>;
    limit: number;
    order_by: string | null;
    order_desc: boolean;
  };
}

export interface CustomerIntelligence {
  customer_id: number;
  name: string;
  email: string | null;
  phone: string | null;
  lifetime_value: number;
  order_count: number;
  average_order_value: number;
  days_since_last_order: number | null;
  segment: string;
  churn_risk: string;
  churn_score: number;
  churn_factors: string[];
  summary: string;
  recommended_action: string;
  recommended_action_type: string;
  evidence: string[];
}

export interface DailyDigest {
  winback: Array<{
    id: number;
    name: string;
    email: string | null;
    total_spent: number;
    order_count: number;
    churn_risk: string;
    segment: string;
    reason: string;
  }>;
  welcome: Array<{
    id: number;
    name: string;
    email: string | null;
    total_spent: number;
    order_count: number;
    segment: string;
    reason: string;
  }>;
  segments_summary: Array<{
    id: number;
    name: string;
    description: string | null;
  }>;
}

export interface ApiError extends Error {
  status?: number;
  detail?: string;
}

