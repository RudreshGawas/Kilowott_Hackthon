"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import AppShell from "@/components/layout/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/components/layout/auth-context";
import type { Customer, Order } from "@/types";
import { formatCurrency, formatDate, statusLabel } from "@/lib/format";
import { Icons } from "@/components/ui/icons";

export default function OrderDetailPage() {
  const { token } = useAuth();
  const router = useRouter();
  const params = useParams();

  const orderId = params.id ? Number(params.id) : NaN;

  const [order, setOrder] = useState<Order | null>(null);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (token && !Number.isNaN(orderId)) {
      loadOrderData(token, orderId);
    }
  }, [token, orderId]);

  async function loadOrderData(accessToken: string, id: number) {
    setLoading(true);
    setError("");
    try {
      const [ord, allCustomers] = await Promise.all([
        api.getOrder(accessToken, id),
        api.getCustomers(accessToken),
      ]);
      setOrder(ord);
      setCustomer(
        ord.customer_id
          ? allCustomers.find((c) => c.id === ord.customer_id) || null
          : null
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load order.");
    } finally {
      setLoading(false);
    }
  }

  if (loading) {
    return (
      <AppShell>
        <div className="section-header">
          <div className="section-title">Order Details</div>
        </div>
        <div className="empty-state">
          <div className="empty-state-icon">⏳</div>
          <div className="empty-state-title">Loading order…</div>
        </div>
      </AppShell>
    );
  }

  if (!order) {
    return (
      <AppShell>
        <div className="section-header">
          <div className="section-title">Order Not Found</div>
        </div>
        <div className="empty-state">
          <div className="empty-state-icon">🔍</div>
          <div className="empty-state-title">Order not found</div>
          <div className="empty-state-desc">
            The requested order does not exist.
          </div>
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
      <div className="section-header">
        <Link
          href="/orders"
          className="btn-action"
          style={{ padding: "6px 14px", fontSize: 13 }}
        >
          {Icons.arrowRight} Back to orders
        </Link>
        <div className="section-title">Order #{order.woo_order_id}</div>
      </div>

      <div className="approval-card" style={{ marginBottom: 24 }}>
        <div className="approval-header">
          <div className="approval-meta">
            <div className="approval-subject">
              {customer ? (
                <>
                  {Icons.store} Customer: {customer.name}
                  {customer.email && (
                    <span style={{ marginLeft: 8, fontSize: 13, color: "var(--text-secondary)" }}>
                      ({customer.email})
                    </span>
                  )}
                </>
              ) : (
                <>
                  {Icons.store} Guest customer
                </>
              )}
            </div>
            {customer?.email && (
              <div className="approval-recipient">
                {Icons.mail} {customer.email}
              </div>
            )}
          </div>
          <div style={{ textAlign: "right" }}>
            <div style={{ fontSize: 20, fontWeight: 700, color: "var(--text-primary)" }}>
              {formatCurrency(order.total, order.currency)}
            </div>
            <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
              Order total
            </div>
          </div>
        </div>
        <div className="customer-metrics" style={{ marginTop: 16 }}>
          <div className="customer-metric">
            <span className="customer-metric-value">
              {statusLabel(order.woo_status)}
            </span>
            <span className="customer-metric-label">WooCommerce Status</span>
          </div>
          <div className="customer-metric">
            <span className="customer-metric-value">
              {statusLabel(order.crm_status)}
            </span>
            <span className="customer-metric-label">CRM Status</span>
          </div>
          <div className="customer-metric">
            <span className="customer-metric-value">{order.currency}</span>
            <span className="customer-metric-label">Currency</span>
          </div>
          <div className="customer-metric">
            <span className="customer-metric-value">
              {order.tracking_info || "\u2014"}
            </span>
            <span className="customer-metric-label">Tracking</span>
          </div>
        </div>
        <div style={{ marginTop: 16, fontSize: 12, color: "var(--text-muted)" }}>
          <div>Created: {formatDate(order.created_at)}</div>
          <div>Modified: {formatDate(order.woo_modified_at)}</div>
        </div>
      </div>

      <div style={{ marginTop: 24 }}>
        <Link
          href="/orders"
          className="btn-action"
        >
          {Icons.arrowRight} Back to orders
        </Link>
      </div>
    </AppShell>
  );
}
