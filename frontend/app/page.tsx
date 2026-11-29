"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import AppShell from "@/components/layout/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/components/layout/auth-context";
import type { Customer, Order, Communication, DailyDigest } from "@/types";
import {
  formatCurrency,
  formatDate,
  statusLabel,
} from "@/lib/format";
import { Icons } from "@/components/ui/icons";

export default function DashboardPage() {
  const { token } = useAuth();
  const router = useRouter();

  const [customers, setCustomers] = useState<Customer[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [communications, setCommunications] = useState<Communication[]>([]);
  const [dailyDigest, setDailyDigest] = useState<DailyDigest | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [syncingWoo, setSyncingWoo] = useState(false);
  const [runningOrchestrator, setRunningOrchestrator] = useState(false);
  const [syncStatus, setSyncStatus] = useState<any>(null);

  useEffect(() => {
    if (token) {
      loadData(token);
    }
  }, [token]);

  async function loadData(accessToken: string) {
    setLoading(true);
    setError("");
    try {
      const [customersRes, ordersRes, communicationsRes, syncRes, digestRes] =
        await Promise.all([
          api.getCustomers(accessToken),
          api.getOrders(accessToken),
          api.getCommunications(accessToken),
          api.syncStatus(accessToken),
          api.getDailyDigest(accessToken).catch(() => null),
        ]);
      setCustomers(customersRes);
      setOrders(ordersRes);
      setCommunications(communicationsRes);
      setSyncStatus(syncRes);
      setDailyDigest(digestRes);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load CRM data."
      );
    } finally {
      setLoading(false);
    }
  }

  async function runOrchestrator() {
    if (!token) return;
    setError("");
    setNotice("");
    setRunningOrchestrator(true);
    try {
      await api.runDailyOrchestrator(token);
      setNotice("Daily AI Orchestrator ran successfully! Segmentation and churn scores updated.");
      await loadData(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run orchestrator.");
    } finally {
      setRunningOrchestrator(false);
    }
  }

  async function handleQuickDraft(customerId: number, customerName: string) {
    if (!token) return;
    setError("");
    setNotice("");
    try {
      await api.draftCommunication(token, customerId);
      setNotice(`AI Draft generated for ${customerName}! It is ready for approval.`);
      const comms = await api.getCommunications(token);
      setCommunications(comms);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Draft generation failed.");
    }
  }

  async function testWooConnection() {
    if (!token) return;
    setError("");
    setNotice("");
    try {
      await api.testWooConnection(token);
      setNotice("WooCommerce API connection succeeded.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "WooCommerce connection check failed."
      );
    }
  }

  async function syncWooCommerce() {
    if (!token) return;
    setError("");
    setNotice("");
    setSyncingWoo(true);
    try {
      const result = await api.syncWooCommerce(token);
      setNotice(
        `Synced ${result.customers_synced ?? 0} customers and ${result.orders_synced ?? 0} orders.`
      );
      await loadData(token);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "WooCommerce sync failed."
      );
    } finally {
      setSyncingWoo(false);
    }
  }

  const totalRevenue = useMemo(
    () => orders.reduce((sum, o) => sum + parseFloat(o.total || "0"), 0),
    [orders]
  );

  const recentOrders = useMemo(
    () => [...orders].slice(0, 5),
    [orders]
  );

  const recentCustomers = useMemo(
    () => [...customers].slice(0, 5),
    [customers]
  );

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
            View Approvals →
          </Link>
        </div>
      )}

      {/* Hero Header */}
      <div className="dashboard-hero">
        <div className="hero-content">
          <div className="hero-eyebrow">WooCommerce CRM + AI Intelligence</div>
          <h2 className="hero-title">
            Turn customer data into
            <br />
            revenue-driving action.
          </h2>
          <p className="hero-description">
            AI-powered RFM segmentation, churn prediction, and automated human-in-the-loop communications.
          </p>
        </div>
        <div className="hero-actions">
          <button
            className="btn-hero btn-hero-primary"
            onClick={runOrchestrator}
            disabled={runningOrchestrator}
          >
            {runningOrchestrator ? (
              <>
                <span className="spinner" /> Orchestrating…
              </>
            ) : (
              <>
                {Icons.agent} Run Daily AI Orchestrator
              </>
            )}
          </button>
          <button
            className="btn-hero btn-hero-outline"
            onClick={() => router.push("/assistant")}
          >
            Ask Your CRM {Icons.arrowRight}
          </button>
        </div>
      </div>

      {/* Stat Cards */}
      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-icon purple">{Icons.customers}</div>
          <div className="stat-info">
            <div className="stat-label">Total Customers</div>
            <div className="stat-value">{customers.length}</div>
            <div className="stat-sub">Scored & segmented in CRM</div>
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-icon blue">{Icons.orders}</div>
          <div className="stat-info">
            <div className="stat-label">Total Orders</div>
            <div className="stat-value">{orders.length}</div>
            <div className="stat-sub">Synced from WooCommerce</div>
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-icon emerald">{Icons.revenue}</div>
          <div className="stat-info">
            <div className="stat-label">Order Revenue</div>
            <div className="stat-value">{formatCurrency(totalRevenue)}</div>
            <div className="stat-sub">Lifetime synced order revenue</div>
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-icon amber">{Icons.mail}</div>
          <div className="stat-info">
            <div className="stat-label">Communications</div>
            <div className="stat-value">{communications.length}</div>
            <div className="stat-sub">
              {communications.filter((c) => c.status === "draft").length} awaiting approval
            </div>
          </div>
        </div>
      </div>

      {/* AI Next Best Action & Daily Digest Panel */}
      {dailyDigest && (
        <div className="approval-card" style={{ marginTop: 28, borderTop: "4px solid var(--color-primary)" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16, flexWrap: "wrap", gap: 12 }}>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ fontSize: 20 }}>⚡</span>
                <h3 style={{ fontSize: 18, fontWeight: 700 }}>AI Next Best Actions & Opportunities</h3>
                <span className="status-badge status-completed" style={{ fontSize: 11 }}>Daily Intelligence</span>
              </div>
              <p style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 4 }}>
                Prioritized follow-ups derived from RFM segmentation, dormancy detection, and churn risk analysis.
              </p>
            </div>
            <button
              className="btn-action"
              onClick={runOrchestrator}
              disabled={runningOrchestrator}
              style={{ fontSize: 12, padding: "6px 12px" }}
            >
              {Icons.sync} Refresh Digest
            </button>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 16 }}>
            {/* Win-back Candidates */}
            <div style={{ background: "var(--color-bg)", border: "1px solid var(--border-color)", borderRadius: "var(--radius-md)", padding: 16 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                <div style={{ fontWeight: 600, color: "var(--color-danger)", display: "flex", alignItems: "center", gap: 6 }}>
                  <span>🎯</span> High-Value At-Risk Winback
                </div>
                <span style={{ fontSize: 12, color: "var(--text-muted)" }}>{dailyDigest.winback.length} candidates</span>
              </div>

              {dailyDigest.winback.length === 0 ? (
                <div style={{ fontSize: 13, color: "var(--text-muted)" }}>No high-risk winback targets identified today.</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {dailyDigest.winback.slice(0, 3).map((item) => (
                    <div key={item.id} style={{ background: "var(--color-surface)", padding: 12, borderRadius: "var(--radius-sm)", border: "1px solid var(--border-light)" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                        <div>
                          <Link href={`/customers/${item.id}`} style={{ fontWeight: 600, color: "var(--text-primary)", fontSize: 14 }}>
                            {item.name}
                          </Link>
                          <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 2 }}>
                            {formatCurrency(item.total_spent)} spent · {item.order_count} orders · <span className="tag tag-churn-high" style={{ padding: "1px 6px", fontSize: 10 }}>{item.churn_risk}</span>
                          </div>
                        </div>
                        <button
                          className="btn-action btn-send"
                          onClick={() => handleQuickDraft(item.id, item.name)}
                          style={{ fontSize: 11, padding: "4px 8px" }}
                        >
                          Draft Win-Back
                        </button>
                      </div>
                      <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 6 }}>
                        Reason: {item.reason}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Welcome Candidates */}
            <div style={{ background: "var(--color-bg)", border: "1px solid var(--border-color)", borderRadius: "var(--radius-md)", padding: 16 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                <div style={{ fontWeight: 600, color: "var(--color-accent-dark)", display: "flex", alignItems: "center", gap: 6 }}>
                  <span>🌟</span> New Customer Welcome Series
                </div>
                <span style={{ fontSize: 12, color: "var(--text-muted)" }}>{dailyDigest.welcome.length} new buyers</span>
              </div>

              {dailyDigest.welcome.length === 0 ? (
                <div style={{ fontSize: 13, color: "var(--text-muted)" }}>No new customers awaiting welcome series today.</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {dailyDigest.welcome.slice(0, 3).map((item) => (
                    <div key={item.id} style={{ background: "var(--color-surface)", padding: 12, borderRadius: "var(--radius-sm)", border: "1px solid var(--border-light)" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                        <div>
                          <Link href={`/customers/${item.id}`} style={{ fontWeight: 600, color: "var(--text-primary)", fontSize: 14 }}>
                            {item.name}
                          </Link>
                          <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 2 }}>
                            First purchase: {formatCurrency(item.total_spent)} · <span className="tag tag-segment" style={{ padding: "1px 6px", fontSize: 10 }}>New Buyer</span>
                          </div>
                        </div>
                        <button
                          className="btn-action btn-approve"
                          onClick={() => handleQuickDraft(item.id, item.name)}
                          style={{ fontSize: 11, padding: "4px 8px" }}
                        >
                          Draft Welcome
                        </button>
                      </div>
                      <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 6 }}>
                        Reason: {item.reason}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Recent Orders Section */}
      <div className="section-header" style={{ marginTop: 28 }}>
        <div className="section-title">Recent Orders</div>
        <Link href="/orders" className="btn-action" style={{ fontSize: 12, padding: "4px 10px" }}>
          View all orders →
        </Link>
      </div>

      {recentOrders.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-icon">📦</div>
          <div className="empty-state-title">No orders yet</div>
          <div className="empty-state-desc">
            Sync your WooCommerce store to import order data.
          </div>
        </div>
      ) : (
        <div className="orders-table-wrap">
          <table className="orders-table">
            <thead>
              <tr>
                <th>Order</th>
                <th>Customer</th>
                <th>Woo Status</th>
                <th>CRM Status</th>
                <th>Total</th>
                <th>Date</th>
              </tr>
            </thead>
            <tbody>
              {recentOrders.map((order) => {
                const customer = customers.find((c) => c.id === order.customer_id);
                return (
                  <tr key={order.id} onClick={() => router.push(`/orders/${order.id}`)} style={{ cursor: "pointer" }}>
                    <td className="order-id-cell">#{order.woo_order_id}</td>
                    <td>
                      <div className="order-customer-cell">
                        <div className="order-customer-mini-avatar">
                          {customer?.name?.[0]?.toUpperCase() || "?"}
                        </div>
                        <span>{customer?.name || "Guest"}</span>
                      </div>
                    </td>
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
                    <td className="order-total">
                      {formatCurrency(order.total, order.currency)}
                    </td>
                    <td style={{ color: "var(--text-secondary)", fontSize: 13 }}>
                      {formatDate(order.created_at)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Recent Customers Section */}
      <div className="section-header" style={{ marginTop: 28 }}>
        <div className="section-title">Recent Customers</div>
        <Link href="/customers" className="btn-action" style={{ fontSize: 12, padding: "4px 10px" }}>
          View all customers →
        </Link>
      </div>

      {recentCustomers.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-icon">👥</div>
          <div className="empty-state-title">No customers yet</div>
          <div className="empty-state-desc">
            Sync your WooCommerce store to import customer data.
          </div>
        </div>
      ) : (
        <div className="customer-grid">
          {recentCustomers.map((customer) => (
            <div
              className="customer-card"
              key={customer.id}
              onClick={() => router.push(`/customers/${customer.id}`)}
              style={{ cursor: "pointer" }}
            >
              <div className="customer-avatar">
                {customer.name ? customer.name[0].toUpperCase() : "?"}
              </div>
              <div className="customer-info">
                <div className="customer-name">
                  {customer.name || "Unknown"}
                </div>
                <div className="customer-email">
                  {customer.email || "No email address"}
                </div>
                <div className="customer-metrics">
                  <div className="customer-metric">
                    <span className="customer-metric-value">
                      {customer.order_count}
                    </span>
                    <span className="customer-metric-label">Orders</span>
                  </div>
                  <div className="customer-metric">
                    <span className="customer-metric-value">
                      {formatCurrency(customer.total_spent)}
                    </span>
                    <span className="customer-metric-label">Spent</span>
                  </div>
                </div>
                <div className="customer-tags" style={{ marginTop: 8 }}>
                  {customer.segment && (
                    <span className="tag tag-segment">{customer.segment}</span>
                  )}
                  {customer.churn_risk && (
                    <span className={`tag tag-churn-${customer.churn_risk}`}>
                      {customer.churn_risk} risk
                    </span>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* WooCommerce Integration Health Section */}
      <div className="sync-section" style={{ marginTop: 28 }}>
        <div className="sync-header-card">
          <h2>WooCommerce Integration & Sync Health</h2>
          <p>
            Verify API credentials and real-time webhook pipeline status. All calls are executed through the backend gateway.
          </p>
          <div className="sync-actions">
            <button
              className="btn-sync btn-sync-primary"
              onClick={testWooConnection}
            >
              {Icons.link} Test Connection
            </button>
            <button
              className="btn-sync btn-sync-secondary"
              onClick={syncWooCommerce}
              disabled={syncingWoo}
            >
              {syncingWoo ? (
                <>
                  <span className="spinner" /> Syncing…
                </>
              ) : (
                <>
                  {Icons.sync} Sync Data
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
