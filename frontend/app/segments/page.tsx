"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import AppShell from "@/components/layout/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/components/layout/auth-context";
import type { Segment, Customer } from "@/types";
import { formatCurrency } from "@/lib/format";
import { Icons } from "@/components/ui/icons";

export default function SegmentsPage() {
  const { token } = useAuth();

  const [segments, setSegments] = useState<Segment[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [selectedSegment, setSelectedSegment] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [runningAction, setRunningAction] = useState<string | null>(null);

  useEffect(() => {
    if (token) {
      loadData(token);
    }
  }, [token]);

  async function loadData(accessToken: string) {
    setLoading(true);
    setError("");
    try {
      const [segs, custs] = await Promise.all([
        api.getSegments(accessToken),
        api.getCustomers(accessToken),
      ]);
      setSegments(segs);
      setCustomers(custs);
      if (segs.length > 0 && !selectedSegment) {
        setSelectedSegment(segs[0].name);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load segments.");
    } finally {
      setLoading(false);
    }
  }

  async function runSegmentation() {
    if (!token) return;
    setError("");
    setNotice("");
    setRunningAction("segment");
    try {
      const res = await api.runSegmentation(token);
      setNotice(
        `RFM Segmentation complete! Categorized ${res.customers_processed} customers.`
      );
      await loadData(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Segmentation failed.");
    } finally {
      setRunningAction(null);
    }
  }

  async function runChurn() {
    if (!token) return;
    setError("");
    setNotice("");
    setRunningAction("churn");
    try {
      const res = await api.runChurnScoring(token);
      setNotice(
        `Churn scoring complete! Analyzed ${res.customers_processed} customers.`
      );
      await loadData(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Churn scoring failed.");
    } finally {
      setRunningAction(null);
    }
  }

  // Count customers per segment
  const segmentStats = useMemo(() => {
    const counts: Record<string, number> = {};
    customers.forEach((c) => {
      const seg = c.segment || "Unassigned";
      counts[seg] = (counts[seg] || 0) + 1;
    });
    return counts;
  }, [customers]);

  const activeSegmentCustomers = useMemo(() => {
    if (!selectedSegment) return [];
    return customers.filter((c) => (c.segment || "Unassigned") === selectedSegment);
  }, [customers, selectedSegment]);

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
          {notice}
        </div>
      )}

      <div className="section-header">
        <div>
          <div className="section-title">Intelligent Customer Segmentation & RFM</div>
          <div style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 4 }}>
            Behavioral categorization powered by Recency, Frequency, and Monetary (RFM) analysis.
          </div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button
            className="btn-action btn-approve"
            onClick={runSegmentation}
            disabled={runningAction !== null}
          >
            {runningAction === "segment" ? (
              <>
                <span className="spinner" /> Calculating RFM…
              </>
            ) : (
              <>
                {Icons.analytics} Run RFM Analysis
              </>
            )}
          </button>
          <button
            className="btn-action btn-send"
            onClick={runChurn}
            disabled={runningAction !== null}
          >
            {runningAction === "churn" ? (
              <>
                <span className="spinner" /> Scoring Churn…
              </>
            ) : (
              <>
                {Icons.agent} Run Churn Scoring
              </>
            )}
          </button>
        </div>
      </div>

      {/* RFM Methodology Banner */}
      <div className="approval-card" style={{ marginBottom: 20, background: "linear-gradient(135deg, #f8fafc 0%, #eff6ff 100%)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
          <span style={{ fontSize: 18 }}>📊</span>
          <span style={{ fontWeight: 700, fontSize: 15 }}>How RFM Segmentation Works</span>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 16, marginTop: 8 }}>
          <div>
            <div style={{ fontWeight: 600, color: "var(--color-primary)", fontSize: 13 }}>Recency (R)</div>
            <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 2 }}>
              How recently the customer purchased. Measured in days since last order (scored 1–5).
            </div>
          </div>
          <div>
            <div style={{ fontWeight: 600, color: "var(--color-info)", fontSize: 13 }}>Frequency (F)</div>
            <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 2 }}>
              How frequently they buy. Number of completed orders in their lifetime (scored 1–5).
            </div>
          </div>
          <div>
            <div style={{ fontWeight: 600, color: "var(--color-accent-dark)", fontSize: 13 }}>Monetary (M)</div>
            <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 2 }}>
              Total lifetime monetary revenue spent in your store (scored 1–5).
            </div>
          </div>
        </div>
      </div>

      {loading ? (
        <div className="empty-state">
          <div className="empty-state-icon">⏳</div>
          <div className="empty-state-title">Loading segments…</div>
        </div>
      ) : segments.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-icon">📊</div>
          <div className="empty-state-title">No segments generated yet</div>
          <div className="empty-state-desc">
            Click "Run RFM Analysis" above to calculate customer scores and form cohorts.
          </div>
        </div>
      ) : (
        <>
          {/* Segment Cards Grid */}
          <div className="customer-grid" style={{ marginBottom: 24 }}>
            {segments.map((seg) => {
              const count = segmentStats[seg.name] || 0;
              const pct = customers.length > 0 ? Math.round((count / customers.length) * 100) : 0;
              const isSelected = selectedSegment === seg.name;

              return (
                <div
                  className="customer-card"
                  key={seg.id}
                  onClick={() => setSelectedSegment(seg.name)}
                  style={{
                    cursor: "pointer",
                    border: isSelected ? "2px solid var(--color-primary)" : undefined,
                    background: isSelected ? "rgba(99, 102, 241, 0.03)" : undefined,
                  }}
                >
                  <div className="customer-info" style={{ width: "100%" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div className="customer-name" style={{ fontSize: 16 }}>{seg.name}</div>
                      <span className="nav-badge" style={{ background: isSelected ? "var(--color-primary)" : "#e2e8f0", color: isSelected ? "#fff" : "var(--text-primary)" }}>
                        {count} ({pct}%)
                      </span>
                    </div>
                    {seg.description && (
                      <div className="customer-email" style={{ marginTop: 4 }}>
                        {seg.description}
                      </div>
                    )}
                    {seg.rule && (
                      <div style={{ fontSize: 11, color: "var(--text-secondary)", marginTop: 8, background: "var(--color-bg)", padding: "4px 8px", borderRadius: 4 }}>
                        Logic: {seg.rule}
                      </div>
                    )}
                    {/* Progress Bar */}
                    <div style={{ width: "100%", height: 4, background: "#e2e8f0", borderRadius: 2, marginTop: 10, overflow: "hidden" }}>
                      <div style={{ width: `${pct}%`, height: "100%", background: "var(--color-primary)" }} />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Selected Segment Customer Table */}
          {selectedSegment && (
            <div className="approval-card">
              <div className="section-header" style={{ marginBottom: 16 }}>
                <div>
                  <h3 style={{ fontSize: 16, fontWeight: 700 }}>
                    Customers in "{selectedSegment}" ({activeSegmentCustomers.length})
                  </h3>
                  <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>
                    Click any customer to open their complete Customer 360° profile.
                  </div>
                </div>
              </div>

              {activeSegmentCustomers.length === 0 ? (
                <div style={{ color: "var(--text-muted)", fontSize: 13, padding: "16px 0" }}>
                  No customers currently fall into this segment.
                </div>
              ) : (
                <div className="orders-table-wrap">
                  <table className="orders-table">
                    <thead>
                      <tr>
                        <th>Customer</th>
                        <th>Email</th>
                        <th>Orders</th>
                        <th>Lifetime Spend</th>
                        <th>Churn Risk</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {activeSegmentCustomers.slice(0, 15).map((c) => (
                        <tr key={c.id}>
                          <td style={{ fontWeight: 600 }}>
                            <Link href={`/customers/${c.id}`} style={{ color: "var(--text-primary)" }}>
                              {c.name || "Unknown"}
                            </Link>
                          </td>
                          <td style={{ color: "var(--text-secondary)", fontSize: 13 }}>{c.email || "—"}</td>
                          <td>{c.order_count}</td>
                          <td style={{ fontWeight: 600 }}>{formatCurrency(c.total_spent)}</td>
                          <td>
                            {c.churn_risk ? (
                              <span className={`tag tag-churn-${c.churn_risk}`}>{c.churn_risk}</span>
                            ) : (
                              "—"
                            )}
                          </td>
                          <td>
                            <Link href={`/customers/${c.id}`} className="btn-action" style={{ fontSize: 11, padding: "3px 8px" }}>
                              View 360° →
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {activeSegmentCustomers.length > 15 && (
                    <div style={{ fontSize: 12, color: "var(--text-muted)", textAlign: "center", marginTop: 12 }}>
                      Showing first 15 of {activeSegmentCustomers.length} customers in this segment.
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </AppShell>
  );
}
