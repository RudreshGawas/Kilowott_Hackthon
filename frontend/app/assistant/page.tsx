"use client";

import { useState } from "react";
import Link from "next/link";
import AppShell from "@/components/layout/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/components/layout/auth-context";
import type { AgentResult, NlQueryResult } from "@/types";
import { formatCurrency, formatDate, statusLabel } from "@/lib/format";
import { Icons } from "@/components/ui/icons";

export default function AssistantPage() {
  const { token } = useAuth();

  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"nl" | "support">("nl");
  const [supportResult, setSupportResult] = useState<AgentResult | null>(null);
  const [nlResult, setNlResult] = useState<NlQueryResult | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(overrideQuery?: string, overrideMode?: "nl" | "support") {
    const q = (overrideQuery ?? query).trim();
    const activeMode = overrideMode ?? mode;
    if (!token || !q) return;

    setError("");
    setLoading(true);
    setSupportResult(null);
    setNlResult(null);

    try {
      if (activeMode === "support") {
        const data = await api.orderSupportAgent(token, q);
        setSupportResult(data);
      } else {
        const data = await api.nlQueryAgent(token, q);
        setNlResult(data);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Assistant request failed.");
    } finally {
      setLoading(false);
    }
  }

  function handleExampleClick(exampleText: string, exampleMode: "nl" | "support") {
    setQuery(exampleText);
    setMode(exampleMode);
    handleSubmit(exampleText, exampleMode);
  }

  function renderCellValue(key: string, val: any, row: any) {
    if (val === null || val === undefined) return "—";
    if (key.includes("spent") || key.includes("total") || key === "price") {
      return <strong>{formatCurrency(val)}</strong>;
    }
    if (key.includes("created_at") || key.includes("sent_at") || key.includes("last_order")) {
      return formatDate(String(val));
    }
    if (key.includes("status")) {
      return (
        <span className={`status-badge status-${String(val).replace(/ /g, "_")}`}>
          {statusLabel(String(val))}
        </span>
      );
    }
    if (key === "churn_risk") {
      return <span className={`tag tag-churn-${val}`}>{val} risk</span>;
    }
    if (key === "name" && row.id && nlResult?.query_type === "customers") {
      return (
        <Link href={`/customers/${row.id}`} style={{ fontWeight: 600, color: "var(--color-primary)" }}>
          {val}
        </Link>
      );
    }
    if (key === "woo_order_id" && row.id && nlResult?.query_type === "orders") {
      return (
        <Link href={`/orders/${row.id}`} style={{ fontWeight: 600, color: "var(--color-primary)" }}>
          #{val}
        </Link>
      );
    }
    return String(val);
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
        <div>
          <div className="section-title">Ask Your CRM & AI Agents</div>
          <div style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 4 }}>
            Query your store database using plain English or run grounded order support workflows.
          </div>
        </div>
      </div>

      <div style={{ maxWidth: 880, margin: "0 auto" }}>
        {/* Mode Selector and Prompt Box */}
        <div className="approval-card" style={{ marginBottom: 20 }}>
          <div style={{ display: "flex", gap: 10, marginBottom: 16 }}>
            <button
              className={`btn-hero ${mode === "nl" ? "btn-hero-primary" : "btn-hero-outline"}`}
              style={{ padding: "8px 16px", fontSize: 13 }}
              onClick={() => setMode("nl")}
            >
              💬 Ask Your CRM (Natural Language Query)
            </button>
            <button
              className={`btn-hero ${mode === "support" ? "btn-hero-primary" : "btn-hero-outline"}`}
              style={{ padding: "8px 16px", fontSize: 13 }}
              onClick={() => setMode("support")}
            >
              🤖 Order Support & Inquiries Agent
            </button>
          </div>

          <div style={{ fontSize: 13, color: "var(--text-muted)", marginBottom: 12 }}>
            Recommended business questions (click to run):
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 8 }}>
              {mode === "nl" ? (
                <>
                  <button
                    type="button"
                    className="btn-action"
                    style={{ fontSize: 12, padding: "5px 12px" }}
                    onClick={() => handleExampleClick("Who are our top 10 customers?", "nl")}
                  >
                    "Who are our top 10 customers?"
                  </button>
                  <button
                    type="button"
                    className="btn-action"
                    style={{ fontSize: 12, padding: "5px 12px" }}
                    onClick={() => handleExampleClick("Which customers spent more than 5000?", "nl")}
                  >
                    "Which customers spent more than 5000?"
                  </button>
                  <button
                    type="button"
                    className="btn-action"
                    style={{ fontSize: 12, padding: "5px 12px" }}
                    onClick={() => handleExampleClick("At risk customers", "nl")}
                  >
                    "At risk customers"
                  </button>
                  <button
                    type="button"
                    className="btn-action"
                    style={{ fontSize: 12, padding: "5px 12px" }}
                    onClick={() => handleExampleClick("Pending orders over 100", "nl")}
                  >
                    "Pending orders over 100"
                  </button>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    className="btn-action"
                    style={{ fontSize: 12, padding: "5px 12px" }}
                    onClick={() => handleExampleClick("Where is order #50000?", "support")}
                  >
                    "Where is order #50000?"
                  </button>
                  <button
                    type="button"
                    className="btn-action"
                    style={{ fontSize: 12, padding: "5px 12px" }}
                    onClick={() => handleExampleClick("Status of order 50001", "support")}
                  >
                    "Status of order 50001"
                  </button>
                  <button
                    type="button"
                    className="btn-action"
                    style={{ fontSize: 12, padding: "5px 12px" }}
                    onClick={() => handleExampleClick("Track shipment for order 50000", "support")}
                  >
                    "Track shipment for order 50000"
                  </button>
                </>
              )}
            </div>
          </div>

          <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
            <input
              type="text"
              placeholder={
                mode === "nl"
                  ? "e.g., Which customers spent over 5000 but haven't ordered in 60 days?"
                  : "e.g., Where is order #50000?"
              }
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSubmit()}
              className="search-box"
              style={{ flex: 1 }}
              disabled={loading}
            />
            <button
              className="btn-action btn-send"
              onClick={() => handleSubmit()}
              disabled={loading || !query.trim()}
              style={{ padding: "8px 20px", fontWeight: 600 }}
            >
              {loading ? (
                <>
                  <span className="spinner" /> Analyzing…
                </>
              ) : (
                <>
                  {Icons.agent} Ask RelateIQ
                </>
              )}
            </button>
          </div>
        </div>

        {/* Support Agent Result */}
        {supportResult && supportResult.reply && (
          <div className="approval-card" style={{ borderLeft: "4px solid var(--color-primary)" }}>
            <div className="section-header" style={{ marginBottom: 12 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ fontSize: 18 }}>🤖</span>
                <span className="section-title">Support Agent Response</span>
                <span className="status-badge status-completed" style={{ fontSize: 11 }}>
                  Grounded Store Data
                </span>
              </div>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                Model: <strong>{supportResult.reply.model}</strong>
              </div>
            </div>

            <div style={{ background: "var(--color-bg)", padding: 16, borderRadius: "var(--radius-md)", whiteSpace: "pre-wrap", lineHeight: 1.6, fontSize: 14 }}>
              {supportResult.reply.body}
            </div>

            {supportResult.reply.subject && (
              <div style={{ marginTop: 12, fontSize: 13, color: "var(--text-secondary)" }}>
                Subject: <strong>{supportResult.reply.subject}</strong>
              </div>
            )}

            {supportResult.tool_calls && supportResult.tool_calls.length > 0 && (
              <div style={{ marginTop: 12, paddingTop: 12, borderTop: "1px solid var(--border-light)", fontSize: 12, color: "var(--text-muted)" }}>
                Tools invoked:{" "}
                {supportResult.tool_calls.map((tc, idx) => (
                  <span key={idx} style={{ background: "#e2e8f0", padding: "2px 8px", borderRadius: 4, marginRight: 6 }}>
                    {tc.tool}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Natural Language Query Result */}
        {nlResult && (
          <div className="approval-card" style={{ borderLeft: "4px solid var(--color-accent-dark)" }}>
            <div className="section-header" style={{ marginBottom: 14 }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span style={{ fontSize: 18 }}>🔍</span>
                  <span className="section-title">
                    Grounded Query Results ({nlResult.count} {nlResult.query_type})
                  </span>
                </div>
                {nlResult.parsed_filters && (
                  <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>
                    Intent filters: {JSON.stringify(nlResult.parsed_filters.filters)}
                  </div>
                )}
              </div>
            </div>

            {nlResult.results && nlResult.results.length > 0 ? (
              <div className="orders-table-wrap">
                <table className="orders-table">
                  <thead>
                    <tr>
                      {Object.keys(nlResult.results[0]).slice(0, 6).map((key) => (
                        <th key={key} style={{ textTransform: "capitalize" }}>
                          {key.replace(/_/g, " ")}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {nlResult.results.map((row, i) => (
                      <tr key={i}>
                        {Object.keys(nlResult.results[0]).slice(0, 6).map((key) => (
                          <td key={key}>{renderCellValue(key, row[key], row)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div style={{ color: "var(--text-muted)", fontSize: 14, padding: "16px 0" }}>
                No records matched your search criteria. Try a different threshold or query.
              </div>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
