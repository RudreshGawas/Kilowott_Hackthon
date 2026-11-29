"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import AppShell from "@/components/layout/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/components/layout/auth-context";
import type { Customer } from "@/types";
import { formatCurrency, formatDate, statusLabel } from "@/lib/format";
import { Icons } from "@/components/ui/icons";

export default function CustomersPage() {
  const { token } = useAuth();
  const router = useRouter();

  const [customers, setCustomers] = useState<Customer[]>([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (token) {
      loadCustomers(token);
    }
  }, [token]);

  async function loadCustomers(accessToken: string) {
    setLoading(true);
    setError("");
    try {
      const data = await api.getCustomers(accessToken);
      setCustomers(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load customers.");
    } finally {
      setLoading(false);
    }
  }

  const filteredCustomers = useMemo(() => {
    if (!searchTerm) return customers;
    const q = searchTerm.toLowerCase();
    return customers.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        (c.email && c.email.toLowerCase().includes(q))
    );
  }, [customers, searchTerm]);

  const handleViewCustomer = useCallback(
    (id: number) => {
      router.push(`/customers/${id}`);
    },
    [router]
  );

  if (loading) {
    return (
      <AppShell>
        <div className="section-header">
          <div className="section-title">Customers</div>
        </div>
        <div className="empty-state">
          <div className="empty-state-icon">⏳</div>
          <div className="empty-state-title">Loading customers…</div>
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
          {filteredCustomers.length} customer{
            filteredCustomers.length !== 1 ? "s" : ""
          }
        </div>
        <div className="search-box">
          <span className="search-icon">{Icons.search}</span>
          <input
            placeholder="Search by name or email…"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>
      </div>

      {filteredCustomers.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-icon">👥</div>
          <div className="empty-state-title">
            {searchTerm ? "No matching customers" : "No customers yet"}
          </div>
          <div className="empty-state-desc">
            {searchTerm
              ? "Try adjusting your search terms."
              : "Sync your WooCommerce store to import customer data."}
          </div>
        </div>
      ) : (
        <div className="customer-grid">
          {filteredCustomers.map((customer) => (
            <div
              className="customer-card"
              key={customer.id}
              onClick={() => handleViewCustomer(customer.id)}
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
                {customer.phone && (
                  <div style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 4 }}>
                    {Icons.phone} {customer.phone}
                  </div>
                )}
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
                    <span className="customer-metric-label">Lifetime value</span>
                  </div>
                </div>
                <div className="customer-tags">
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
    </AppShell>
  );
}
