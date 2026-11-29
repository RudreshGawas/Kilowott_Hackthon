"use client";

import { useEffect, useMemo, useState } from "react";
import AppShell from "@/components/layout/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/components/layout/auth-context";
import type { Customer, Communication } from "@/types";
import { formatDate, statusLabel } from "@/lib/format";
import { Icons } from "@/components/ui/icons";

export default function ApprovalsPage() {
  const { token } = useAuth();

  const [customers, setCustomers] = useState<Customer[]>([]);
  const [communications, setCommunications] = useState<Communication[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [sendingId, setSendingId] = useState<number | null>(null);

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
      setError(err instanceof Error ? err.message : "Could not load approvals.");
    } finally {
      setLoading(false);
    }
  }

  async function approve(id: number) {
    if (!token) return;
    try {
      await api.approveCommunication(token, id);
      await loadData(token);
    } catch {
      setError("Could not approve this draft.");
    }
  }

  async function send(id: number) {
    if (
      !token ||
      !window.confirm(
        "Send this approved email via Resend? In test mode, it goes only to your configured test recipient."
      )
    )
      return;
    setError("");
    setSendingId(id);
    try {
      const result = await api.sendCommunication(token, id);
      await loadData(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Email could not be sent.");
    } finally {
      setSendingId(null);
    }
  }

  const drafts = useMemo(
    () =>
      communications.filter(
        (c) =>
          c.status === "draft" ||
          c.status === "failed" ||
          c.status === "approved"
      ),
    [communications]
  );

  return (
    <AppShell>
      {error && (
        <div className="toast toast-error">
          <span className="toast-icon">{Icons.errorIcon}</span>
          {error}
        </div>
      )}
      <div className="section-header">
        <div className="section-title">Approval Queue</div>
      </div>

      {loading ? (
        <div className="empty-state">
          <div className="empty-state-icon">⏳</div>
          <div className="empty-state-title">Loading approvals…</div>
        </div>
      ) : drafts.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-icon">✉️</div>
          <div className="empty-state-title">No drafts awaiting approval</div>
          <div className="empty-state-desc">
            When order status changes trigger AI drafts, they will appear here for your review.
          </div>
        </div>
      ) : (
        <div className="approvals-list">
          {drafts.map((msg) => {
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
                  </div>
                  <div className="approval-actions">
                    {(msg.status === "draft" || msg.status === "failed") && (
                      <button
                        className="btn-action btn-approve"
                        onClick={() => approve(msg.id)}
                      >
                        {Icons.check}
                        {msg.status === "failed"
                          ? "Review & re-approve"
                          : "Approve draft"}
                      </button>
                    )}
                    {msg.status === "approved" && (
                      <button
                        className="btn-action btn-send"
                        onClick={() => void send(msg.id)}
                        disabled={sendingId !== null || !recipient}
                        title={
                          !recipient
                            ? "A customer email address is required"
                            : undefined
                        }
                      >
                        {sendingId === msg.id ? (
                          <>
                            <span className="spinner" /> Sending…
                          </>
                        ) : (
                          <>
                            {Icons.send} Send email
                          </>
                        )}
                      </button>
                    )}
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
