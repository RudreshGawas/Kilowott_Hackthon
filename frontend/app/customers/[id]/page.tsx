"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import AppShell from "@/components/layout/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/components/layout/auth-context";
import type { Customer, Order, Communication, CustomerIntelligence } from "@/types";
import { formatCurrency, formatDate, statusLabel, initials } from "@/lib/format";
import { Icons } from "@/components/ui/icons";

export default function CustomerDetailPage() {
  const { token } = useAuth();
  const router = useRouter();
  const params = useParams();

  const customerId = params.id ? Number(params.id) : NaN;

  const [customer, setCustomer] = useState<Customer | null>(null);
  const [intelligence, setIntelligence] = useState<CustomerIntelligence | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [communications, setCommunications] = useState<Communication[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [drafting, setDrafting] = useState(false);
  const [activeTab, setActiveTab] = useState<"timeline" | "orders">("timeline");

  useEffect(() => {
    if (token && !Number.isNaN(customerId)) {
      loadCustomerData(token, customerId);
    }
  }, [token, customerId]);

  async function loadCustomerData(accessToken: string, id: number) {
    setLoading(true);
    setError("");
    try {
      const [cust, intel, allOrders, allComms] = await Promise.all([
        api.getCustomer(accessToken, id),
        api.getCustomerIntelligence(accessToken, id).catch(() => null),
        api.getOrders(accessToken),
        api.getCommunications(accessToken),
      ]);
      setCustomer(cust);
      setIntelligence(intel);
      setOrders(allOrders.filter((o) => o.customer_id === id));
      setCommunications(allComms.filter((c) => c.customer_id === id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load customer data.");
    } finally {
      setLoading(false);
    }
  }

  async function handleDraftAction() {
    if (!token || !customer) return;
    setDrafting(true);
    setError("");
    setNotice("");
    try {
      const latestOrder = customerOrders[0];
      await api.draftCommunication(token, customer.id, latestOrder?.id);
      setNotice("Personalized draft created! It is awaiting your review in the Approval Queue.");
      // Reload communications
      const allComms = await api.getCommunications(token);
      setCommunications(allComms.filter((c) => c.customer_id === customer.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate AI draft.");
    } finally {
      setDrafting(false);
    }
  }

  const customerOrders = useMemo(
    () => [...orders].sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()),
    [orders]
  );

  const customerComms = useMemo(
    () => [...communications].sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()),
    [communications]
  );

  // Combined timeline of orders and communications
  const activityTimeline = useMemo(() => {
    const items: Array<{
      id: string;
      date: string;
      type: "order" | "communication";
      title: string;
      subtitle: string;
      badge: string;
      badgeClass: string;
      data: any;
    }> = [];

    orders.forEach((o) => {
      items.push({
        id: `order-${o.id}`,
        date: o.created_at,
        type: "order",
        title: `Order #${o.woo_order_id} placed`,
        subtitle: `Amount: ${formatCurrency(o.total, o.currency)} · ${statusLabel(o.crm_status)}`,
        badge: statusLabel(o.woo_status),
        badgeClass: `status-${o.woo_status.replace(/ /g, "_")}`,
        data: o,
      });
    });

    communications.forEach((c) => {
      items.push({
        id: `comm-${c.id}`,
        date: c.sent_at || c.created_at,
        type: "communication",
        title: c.subject,
        subtitle: c.sent_at ? `Sent via Email` : `Draft awaiting approval`,
        badge: statusLabel(c.status),
        badgeClass: `status-${c.status}`,
        data: c,
      });
    });

    return items.sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime());
  }, [orders, communications]);

  if (loading) {
    return (
      <AppShell>
        <div className="section-header">
          <div className="section-title">Customer Profile</div>
        </div>
        <div className="empty-state">
          <div className="empty-state-icon">⏳</div>
          <div className="empty-state-title">Loading customer profile & intelligence…</div>
        </div>
      </AppShell>
    );
  }

  if (!customer) {
    return (
      <AppShell>
        <div className="section-header">
          <div className="section-title">Customer Not Found</div>
        </div>
        <div className="empty-state">
          <div className="empty-state-icon">🔍</div>
          <div className="empty-state-title">Customer not found</div>
          <div className="empty-state-desc">The requested customer record does not exist.</div>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell>
      {error && (
        <div className="toast toast-error">
          <span className="toast-icon">{Icons.errorIcon}</span>
          {error}
        </div>
      )}
      {notice && (
        <div className="toast toast-success">
          <span className="toast-icon">{Icons.successIcon}</span>
          <span>{notice}</span>
          <Link href="/approvals" style={{ marginLeft: 12, fontWeight: 600, textDecoration: "underline" }}>
            Open Approvals →
          </Link>
        </div>
      )}

      <div className="section-header" style={{ marginBottom: 16 }}>
        <Link href="/customers" className="btn-action" style={{ padding: "6px 14px", fontSize: 13 }}>
          {Icons.arrowRight} Back to customers
        </Link>
        <div className="section-title">Customer 360° — {customer.name || "Customer Profile"}</div>
      </div>

      {/* Customer Header Card */}
      <div className="approval-card" style={{ marginBottom: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 16 }}>
          <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
            <div className="customer-avatar" style={{ width: 64, height: 64, fontSize: 24 }}>
              {initials(customer.name)}
            </div>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <h2 style={{ fontSize: 20, fontWeight: 700 }}>{customer.name || "Unknown"}</h2>
                {customer.segment && <span className="tag tag-segment">{customer.segment}</span>}
                {customer.churn_risk && (
                  <span className={`tag tag-churn-${customer.churn_risk}`}>
                    {customer.churn_risk} risk
                  </span>
                )}
              </div>
              <div style={{ display: "flex", gap: 16, marginTop: 6, color: "var(--text-secondary)", fontSize: 13 }}>
                {customer.email && (
                  <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    {Icons.mail} {customer.email}
                  </span>
                )}
                {customer.phone && (
                  <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    {Icons.phone} {customer.phone}
                  </span>
                )}
                <span>WooCommerce ID: #{customer.woo_customer_id}</span>
              </div>
            </div>
          </div>

          <div style={{ display: "flex", gap: 10 }}>
            <button
              className="btn-action btn-send"
              onClick={handleDraftAction}
              disabled={drafting}
              style={{ padding: "8px 16px", fontWeight: 600 }}
            >
              {drafting ? (
                <>
                  <span className="spinner" /> Generating Draft…
                </>
              ) : (
                <>
                  {Icons.agent} Generate AI Message Draft
                </>
              )}
            </button>
            <Link href="/approvals" className="btn-action" style={{ padding: "8px 16px" }}>
              {Icons.approvals} Review Queue
            </Link>
          </div>
        </div>

        {/* 4 Stat Metrics */}
        <div className="customer-metrics" style={{ marginTop: 20 }}>
          <div className="customer-metric">
            <span className="customer-metric-value">{customer.order_count}</span>
            <span className="customer-metric-label">Completed Orders</span>
          </div>
          <div className="customer-metric">
            <span className="customer-metric-value">{formatCurrency(customer.total_spent)}</span>
            <span className="customer-metric-label">Lifetime Value (LTV)</span>
          </div>
          <div className="customer-metric">
            <span className="customer-metric-value">
              {intelligence?.average_order_value ? formatCurrency(intelligence.average_order_value) : "\u2014"}
            </span>
            <span className="customer-metric-label">Average Order Value</span>
          </div>
          <div className="customer-metric">
            <span className="customer-metric-value">
              {intelligence?.days_since_last_order !== null && intelligence?.days_since_last_order !== undefined
                ? `${intelligence.days_since_last_order} days`
                : "\u2014"}
            </span>
            <span className="customer-metric-label">Recency (Last Order)</span>
          </div>
        </div>
      </div>

      {/* AI Customer Intelligence Card */}
      {intelligence && (
        <div className="approval-card" style={{ marginBottom: 20, borderLeft: "4px solid var(--color-primary)" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ fontSize: 18 }}>🧠</span>
              <span style={{ fontWeight: 700, fontSize: 16 }}>AI Customer Intelligence</span>
              <span className="status-badge status-completed" style={{ fontSize: 11, padding: "2px 8px" }}>
                Analysis Grounded
              </span>
            </div>
            <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
              Churn Risk Score: <strong style={{ color: intelligence.churn_score > 60 ? "var(--color-danger)" : "var(--color-accent-dark)" }}>{intelligence.churn_score}/100</strong>
            </div>
          </div>

          <div style={{ background: "var(--color-bg)", padding: 14, borderRadius: "var(--radius-md)", marginBottom: 14 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: 0.5, marginBottom: 4 }}>
              Behavioral & Spending Summary
            </div>
            <p style={{ fontSize: 14, lineHeight: 1.6, color: "var(--text-primary)" }}>{intelligence.summary}</p>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, marginBottom: 14 }}>
            {/* Recommended Action */}
            <div style={{ background: "#f0fdf4", border: "1px solid #bbf7d0", padding: 14, borderRadius: "var(--radius-md)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 6, color: "#166534", fontWeight: 600, fontSize: 13, marginBottom: 6 }}>
                <span>🎯</span> Recommended Action
              </div>
              <p style={{ fontSize: 13, color: "#14532d", lineHeight: 1.5 }}>{intelligence.recommended_action}</p>
            </div>

            {/* Contributing Churn Factors */}
            <div style={{ background: "#fef2f2", border: "1px solid #fecaca", padding: 14, borderRadius: "var(--radius-md)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 6, color: "#991b1b", fontWeight: 600, fontSize: 13, marginBottom: 6 }}>
                <span>⚠️</span> Risk & Retention Factors
              </div>
              <ul style={{ fontSize: 12, color: "#7f1d1d", paddingLeft: 18, lineHeight: 1.5 }}>
                {intelligence.churn_factors.length > 0 ? (
                  intelligence.churn_factors.map((factor, i) => <li key={i}>{factor}</li>)
                ) : (
                  <li>Consistent order cadence; low risk profile.</li>
                )}
              </ul>
            </div>
          </div>

          {/* Evidence Pills */}
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", fontSize: 12 }}>
            <span style={{ fontWeight: 600, color: "var(--text-muted)" }}>Grounded Data Evidence:</span>
            {intelligence.evidence.map((item, i) => (
              <span key={i} style={{ background: "var(--color-surface)", border: "1px solid var(--border-color)", padding: "2px 8px", borderRadius: 4, color: "var(--text-secondary)" }}>
                ✓ {item}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Tabs Switcher: Activity Timeline vs Orders */}
      <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        <button
          className={`btn-hero ${activeTab === "timeline" ? "btn-hero-primary" : "btn-hero-outline"}`}
          style={{ padding: "6px 16px", fontSize: 13 }}
          onClick={() => setActiveTab("timeline")}
        >
          Activity Timeline ({activityTimeline.length})
        </button>
        <button
          className={`btn-hero ${activeTab === "orders" ? "btn-hero-primary" : "btn-hero-outline"}`}
          style={{ padding: "6px 16px", fontSize: 13 }}
          onClick={() => setActiveTab("orders")}
        >
          Orders History ({customerOrders.length})
        </button>
      </div>

      {activeTab === "timeline" ? (
        activityTimeline.length === 0 ? (
          <div className="empty-state">
            <div className="empty-state-icon">📋</div>
            <div className="empty-state-title">No customer activity recorded yet</div>
            <div className="empty-state-desc">Orders and customer communications will appear here sequentially.</div>
          </div>
        ) : (
          <div className="approvals-list">
            {activityTimeline.map((item) => (
              <div className="approval-card" key={item.id} style={{ display: "flex", gap: 16, alignItems: "flex-start" }}>
                <div
                  style={{
                    width: 36,
                    height: 36,
                    borderRadius: "50%",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    background: item.type === "order" ? "#dbeafe" : "#fef3c7",
                    color: item.type === "order" ? "#1d4ed8" : "#b45309",
                    flexShrink: 0,
                    marginTop: 2,
                  }}
                >
                  {item.type === "order" ? Icons.orders : Icons.mail}
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
                    <div style={{ fontWeight: 600, fontSize: 15 }}>{item.title}</div>
                    <span className={`status-badge ${item.badgeClass}`}>{item.badge}</span>
                  </div>
                  <div style={{ fontSize: 13, color: "var(--text-secondary)", marginBottom: item.type === "communication" ? 8 : 0 }}>
                    {item.subtitle}
                  </div>
                  {item.type === "communication" && (
                    <pre className="approval-body" style={{ maxHeight: 120, overflow: "hidden", fontSize: 12 }}>
                      {item.data.body}
                    </pre>
                  )}
                  <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 6 }}>
                    {formatDate(item.date)}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )
      ) : (
        customerOrders.length === 0 ? (
          <div className="empty-state">
            <div className="empty-state-icon">📦</div>
            <div className="empty-state-title">No orders found</div>
            <div className="empty-state-desc">This customer has no orders synced yet.</div>
          </div>
        ) : (
          <div className="orders-table-wrap">
            <table className="orders-table">
              <thead>
                <tr>
                  <th>Order</th>
                  <th>Woo Status</th>
                  <th>CRM Status</th>
                  <th>Total</th>
                  <th>Date</th>
                </tr>
              </thead>
              <tbody>
                {customerOrders.map((order) => (
                  <tr key={order.id} onClick={() => router.push(`/orders/${order.id}`)} style={{ cursor: "pointer" }}>
                    <td className="order-id-cell">#{order.woo_order_id}</td>
                    <td>
                      <span className={`status-badge status-${order.woo_status.replace(/ /g, "_")}`}>
                        <span className="status-dot" />
                        {statusLabel(order.woo_status)}
                      </span>
                    </td>
                    <td>
                      <span className={`status-badge status-${order.crm_status.replace(/ /g, "_")}`}>
                        <span className="status-dot" />
                        {statusLabel(order.crm_status)}
                      </span>
                    </td>
                    <td className="order-total">{formatCurrency(order.total, order.currency)}</td>
                    <td style={{ color: "var(--text-secondary)", fontSize: 13 }}>{formatDate(order.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      )}
    </AppShell>
  );
}
