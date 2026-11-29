import type {
  ApiError,
  Customer,
  Order,
  Communication,
  SyncStatus,
  Token,
  User,
  Segment,
  AnalyticsResult,
  AgentResult,
  NlQueryResult,
  CustomerIntelligence,
  DailyDigest,
} from "@/types";

const rawBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  process.env.NEXT_PUBLIC_API_URL ||
  "http://localhost:8000";
const API_BASE_URL = rawBaseUrl.replace(/\/+$/, "");

class ApiErrorClass extends Error implements ApiError {
  status?: number;
  detail?: string;

  constructor(message: string, status?: number, detail?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function parseJson<T>(response: Response): Promise<T> {
  const text = await response.text();
  if (!text) return null as unknown as T;
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new ApiErrorClass(
      `Invalid JSON response (${response.status})`,
      response.status
    );
  }
}

function buildUrl(
  path: string,
  params?: Record<string, string | number | boolean | undefined | null>
): string {
  let base = API_BASE_URL;
  try {
    new URL(base);
  } catch {
    base = "http://localhost:8000";
  }
  const cleanPath = path.startsWith("/") ? path : `/${path}`;
  const url = new URL(`${base}${cleanPath}`);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.append(key, String(value));
      }
    }
  }
  return url.toString();
}

async function request<T>(
  path: string,
  method: string = "GET",
  body?: unknown,
  token?: string,
  params?: Record<string, string | number | boolean | undefined | null>
): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 30000);

  try {
    const response = await fetch(buildUrl(path, params), {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    clearTimeout(timeoutId);

    if (!response.ok) {
      const errorBody = (await parseJson<{ detail?: string }>(response)) || {};
      throw new ApiErrorClass(
        errorBody.detail || `Request failed (${response.status})`,
        response.status,
        errorBody.detail
      );
    }

    return parseJson<T>(response);
  } catch (error) {
    clearTimeout(timeoutId);
    if (error instanceof ApiErrorClass) throw error;
    if (error instanceof Error && error.name === "AbortError") {
      throw new ApiErrorClass("Request timed out", 408);
    }
    throw new ApiErrorClass(
      error instanceof Error ? error.message : "Request failed"
    );
  }
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    request<Token>("/api/auth/login", "POST", { email, password }),

  me: (token: string) =>
    request<User>("/api/auth/me", "GET", undefined, token),

  // WooCommerce
  testWooConnection: (token: string) =>
    request<{ connected: boolean }>(
      "/api/woocommerce/test-connection",
      "POST",
      undefined,
      token
    ),

  syncWooCommerce: (token: string) =>
    request<{ customers_synced: number; orders_synced: number }>(
      "/api/woocommerce/sync",
      "POST",
      undefined,
      token
    ),

  syncStatus: (token: string) =>
    request<SyncStatus>(
      "/api/woocommerce/sync-status",
      "GET",
      undefined,
      token
    ),

  // Customers
  getCustomers: (token: string) =>
    request<Customer[]>("/api/customers", "GET", undefined, token),

  getCustomer: (token: string, id: number) =>
    request<Customer>(`/api/customers/${id}`, "GET", undefined, token),

  getCustomerIntelligence: (token: string, customerId: number) =>
    request<CustomerIntelligence>(
      `/api/customers/${customerId}/intelligence`,
      "GET",
      undefined,
      token
    ),

  // Orders
  getOrders: (token: string) =>
    request<Order[]>("/api/orders", "GET", undefined, token),

  getOrder: (token: string, id: number) =>
    request<Order>(`/api/orders/${id}`, "GET", undefined, token),

  // Communications
  getCommunications: (token: string) =>
    request<Communication[]>("/api/communications", "GET", undefined, token),

  draftCommunication: (token: string, customerId: number, orderId?: number) =>
    request<Communication>(
      "/api/communications/draft",
      "POST",
      { customer_id: customerId, order_id: orderId },
      token
    ),

  approveCommunication: (token: string, id: number) =>
    request<Communication>(
      `/api/communications/${id}/approve`,
      "POST",
      undefined,
      token
    ),

  sendCommunication: (token: string, id: number) =>
    request<{ delivered_to: string; test_mode: boolean }>(
      `/api/communications/${id}/send`,
      "POST",
      undefined,
      token
    ),

  // Analytics
  runSegmentation: (token: string) =>
    request<AnalyticsResult>(
      "/api/analytics/segment",
      "POST",
      undefined,
      token
    ),

  runChurnScoring: (token: string) =>
    request<AnalyticsResult>(
      "/api/analytics/churn",
      "POST",
      undefined,
      token
    ),

  runDailyOrchestrator: (token: string) =>
    request<AnalyticsResult>(
      "/api/analytics/daily-orchestrator",
      "POST",
      undefined,
      token
    ),

  getDailyDigest: (token: string) =>
    request<DailyDigest>(
      "/api/analytics/daily-digest",
      "GET",
      undefined,
      token
    ),

  getSegments: (token: string) =>
    request<Segment[]>("/api/analytics/segments", "GET", undefined, token),

  // Agents
  orderSupportAgent: (
    token: string,
    query: string,
    customerId?: number,
    orderId?: number
  ) =>
    request<AgentResult>(
      "/api/agents/order-support",
      "POST",
      { query, customer_id: customerId, order_id: orderId },
      token,
      { query, customer_id: customerId, order_id: orderId }
    ),

  nlQueryAgent: (token: string, query: string) =>
    request<NlQueryResult>(
      "/api/agents/nl-query",
      "POST",
      { query },
      token,
      { query }
    ),
};

export type {
  Customer,
  Order,
  Communication,
  SyncStatus,
  Token,
  AnalyticsResult,
  AgentResult,
  NlQueryResult,
};
export { ApiErrorClass as ApiError };
