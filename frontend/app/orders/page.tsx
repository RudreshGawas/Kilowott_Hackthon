"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import AppShell from "@/components/layout/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/components/layout/auth-context";
import type { Customer, Order } from "@/types";
import { formatCurrency, formatDate, statusLabel } from "@/lib/format";
import { Icons } from "@/components/ui/icons";

export default function OrdersPage() {
  const { token } = useAuth();
  const router = useRouter();

  const [customers, setCustomers] = useState<Customer[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (token) {
      loadData(token);
    }
  }, [token]);

  async function loadData(accessToken: string) {
    setLoading(true);
    setError("");
    try {
      const [customersRes, ordersRes] = await Promise.all([
        api.getCustomers(accessToken),
        api.getOrders(accessToken),
      ]);
      setCustomers(customersRes);
      setOrders(ordersRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load orders.");
    } finally {
      setLoading(false);
    }
  }

  const sortedOrders = useMemo(
    () =>
      [...orders].sort(
        (a, b) =>
          new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      ),
    [orders]
  );

  if (loading) {
    return (
      <AppShell>
        <div className="section-header">
          <div className="section-title">Orders</div>
        </div>
        <div className="empty-state">
          <div className="empty-state-icon">⏳</div>
          <div className="empty-state-title">Loading orders…</div>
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
        <div className="section-title">
          {sortedOrders.length} order{sortedOrders.length !== 1 ? "s" : ""}
        </div>
      </div>

      {sortedOrders.length === 0 ? (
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
                <th>Status</th>
                <th>CRM Status</th>
                <th>Total</th>
                <th>Date</th>
              </tr>
            </thead>
            <tbody>
              {sortedOrders.map((order) => {
                const customer = customers.find((c) => c.id === order.customer_id);
                return (
                  <tr
                    key={order.id}
                    onClick={() => router.push(`/orders/${order.id}`)}
                    style={{ cursor: "pointer" }}
                  >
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
    </AppShell>
  );
}
