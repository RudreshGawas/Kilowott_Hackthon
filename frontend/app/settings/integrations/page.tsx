"use client";

import { useEffect, useState } from "react";
import AppShell from "@/components/layout/AppShell";
import { api } from "@/lib/api";
import { useAuth } from "@/components/layout/auth-context";
import { Icons } from "@/components/ui/icons";

export default function IntegrationsPage() {
  const { token } = useAuth();

  const [connected, setConnected] = useState<boolean | null>(null);
  const [syncStatus, setSyncStatus] = useState<any>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [testing, setTesting] = useState(false);
  const [syncing, setSyncing] = useState(false);

  useEffect(() => {
    if (token) {
      loadStatus(token);
    }
  }, [token]);

  async function loadStatus(accessToken: string) {
    setLoading(true);
    setError("");
    try {
      const [connRes, statusRes] = await Promise.all([
        api.testWooConnection(accessToken),
        api.syncStatus(accessToken),
      ]);
      setConnected(connRes.connected);
      setSyncStatus(statusRes);
    } catch (err) {
      setConnected(false);
      setError(err instanceof Error ? err.message : "Could not load integration status.");
    } finally {
      setLoading(false);
    }
  }

  async function testConnection() {
    if (!token) return;
    setError("");
    setNotice("");
    setTesting(true);
    try {
      await api.testWooConnection(token);
      setConnected(true);
      setNotice("WooCommerce API connection succeeded.");
      await loadStatus(token);
    } catch (err) {
      setConnected(false);
      setError(
        err instanceof Error ? err.message : "WooCommerce connection check failed."
      );
    } finally {
      setTesting(false);
    }
  }

  async function syncData() {
    if (!token) return;
    setError("");
    setNotice("");
    setSyncing(true);
    try {
      const result = await api.syncWooCommerce(token);
      setNotice(
        `Synced ${result.customers_synced ?? 0} customers and ${result.orders_synced ?? 0} orders.`
      );
      await loadStatus(token);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "WooCommerce sync failed."
      );
    } finally {
      setSyncing(false);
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
      {notice && (
        <div className="toast toast-success">
          <span className="toast-icon">{Icons.successIcon}</span>
          {notice}
        </div>
      )}
      <div className="section-header">
        <div className="section-title">WooCommerce Integration</div>
      </div>
      <div className="sync-section">
        <div className="sync-header-card">
          <h2>Store Connection</h2>
          <p>
            Connect and sync your WooCommerce store. All API calls go through the backend; credentials are never exposed to the browser.
          </p>
          <div className="sync-actions">
            <button
              className="btn-sync btn-sync-primary"
              onClick={testConnection}
              disabled={testing}
            >
              {testing ? (
                <>
                  <span className="spinner" /> Checking…
                </>
              ) : (
                <>
                  {Icons.link} Test Connection
                </>
              )}
            </button>
            <button
              className="btn-sync btn-sync-secondary"
              onClick={syncData}
              disabled={syncing}
            >
              {syncing ? (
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
          <div style={{ marginTop: 16, fontSize: 13, color: "var(--text-muted)" }}>
            <div>
              Connection:{" "}
              <span
                style={{
                  fontWeight: 600,
                  color: connected === null ? "var(--text-muted)" : connected ? "var(--color-accent-dark)" : "var(--color-danger)",
                }}
              >
                {connected === null ? "Unknown" : connected ? "Connected" : "Not connected"}
              </span>
            </div>
          </div>
        </div>

        {syncStatus && syncStatus.sync_state?.length > 0 && (
          <div className="sync-status-card" style={{ marginTop: 16 }}>
            <div className="sync-status-header">
              <span className="sync-status-title">Sync State</span>
            </div>
            <table className="sync-table">
              <thead>
                <tr>
                  <th>Resource</th>
                  <th>Last Modified Cursor</th>
                  <th>Last Run</th>
                </tr>
              </thead>
              <tbody>
                {syncStatus.sync_state.map((state: any) => (
                  <tr key={state.resource}>
                    <td style={{ fontWeight: 600 }}>{state.resource}</td>
                    <td>{state.last_modified_cursor || "Never synced"}</td>
                    <td>{state.last_run_at || "Never"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppShell>
  );
}
