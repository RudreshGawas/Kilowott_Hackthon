"use client";

import { useEffect, useState } from "react";
import AppShell from "@/components/layout/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/components/layout/auth-context";
import type { Customer, Communication } from "@/types";
import { formatDate, statusLabel } from "@/lib/format";
import { Icons } from "@/components/ui/icons";

export default function CommunicationsPage() {
  const { token } = useAuth();

  const [customers, setCustomers] = useState<Customer[]>([]);
  const [communications, setCommunications] = useState<Communication[]>([]);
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
      const [customersRes, communicationsRes] = await Promise.all([
        api.getCustomers(accessToken),
        api.getCommunications(accessToken),
      ]);
      setCustomers(customersRes);
      setCommunications(communicationsRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load communications.");
    } finally {
      setLoading(false);
    }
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
        <div className="section-title">Communications</div>
      </div>

      {loading ? (
        <div className="empty-state">
          <div className="empty-state-icon">⏳</div>
          <div className="empty-state-title">Loading communications…</div>
        </div>
      ) : communications.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-icon">✉️</div>
          <div className="empty-state-title">No communications yet</div>
          <div className="empty-state-desc">
            No messages have been created or sent yet.
          </div>
        </div>
      ) : (
        <div className="approvals-list">
          {communications.map((msg) => {
            const recipient = customers.find((c) => c.id === msg.customer_id)?.email;
            return (
              <div className="approval-card" key={msg.id}>
                <div className="approval-header">
                  <div className="approval-meta">
                    <span
                      className={`status-badge status-${msg.status}`}
                      style={{ marginBottom: 8, display: "inline-flex" }}
                    >
                      <span className="status-dot" />
                      {statusLabel(msg.status)}
                    </span>
                    <div className="approval-subject">{msg.subject}</div>
                    <div className="approval-recipient">
                      {Icons.mail}
                      <span>To: {recipient || "No email address"}</span>
                    </div>
                  </div>
                </div>
                <pre className="approval-body">{msg.body}</pre>
                <div className="approval-footer">
                  <div className="approval-timestamp">
                    {msg.sent_at
                      ? `Sent ${formatDate(msg.sent_at)}`
                      : `Created ${formatDate(msg.created_at)}`}
                    {msg.approved_by && ` · Approved by ${msg.approved_by}`}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </AppShell>
  );
}
