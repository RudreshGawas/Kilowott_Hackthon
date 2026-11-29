"use client";

import { FormEvent, useEffect, useState } from "react";

type Customer = {
  id: number;
  woo_customer_id: number;
  email: string | null;
  name: string;
  phone: string | null;
  total_spent: string;
  order_count: number;
  segment: string | null;
  churn_risk: string | null;
};

type Communication = {
  id: number;
  subject: string;
  body: string;
  status: string;
  customer_id: number;
  sent_at: string | null;
};

type Order = {
  id: number;
  woo_order_id: number;
  customer_id: number | null;
  woo_status: string;
  crm_status: string;
  total: string;
  currency: string;
  tracking_info: string | null;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function Home() {
  const [token, setToken] = useState<string | null>(null);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [communications, setCommunications] = useState<Communication[]>([]);
  const [active, setActive] = useState("Customers");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [sendingId, setSendingId] = useState<number | null>(null);
  const [testingWooConnection, setTestingWooConnection] = useState(false);

  async function load(accessToken: string) {
    const headers = { Authorization: `Bearer ${accessToken}` };
    const [customerResponse, orderResponse, communicationResponse] = await Promise.all([
      fetch(`${API_URL}/api/customers`, { headers }),
      fetch(`${API_URL}/api/orders`, { headers }),
      fetch(`${API_URL}/api/communications`, { headers }),
    ]);
    if (
      customerResponse.status === 401
      || orderResponse.status === 401
      || communicationResponse.status === 401
    ) {
      setToken(null);
      throw new Error("Your session expired. Please sign in again.");
    }
    if (!customerResponse.ok || !orderResponse.ok || !communicationResponse.ok) {
      throw new Error("Could not load CRM data. Check that the API is available.");
    }
    const [customerData, orderData, communicationData] = await Promise.all([
      customerResponse.json(),
      orderResponse.json(),
      communicationResponse.json(),
    ]);
    setCustomers(customerData);
    setOrders(orderData);
    setCommunications(communicationData);
  }

  useEffect(() => {
    if (token) {
      load(token).catch((loadError: Error) => setError(loadError.message));
    }
  }, [token]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const response = await fetch(`${API_URL}/api/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!response.ok) {
        throw new Error(response.status === 503
          ? "Authentication is not configured on the backend."
          : "Email or password is incorrect.");
      }
      const result: { access_token: string } = await response.json();
      setToken(result.access_token);
      setPassword("");
    } catch (loginError) {
      setError(loginError instanceof Error ? loginError.message : "Sign-in failed.");
    } finally {
      setLoading(false);
    }
  }

  async function approve(id: number) {
    if (!token) return;
    const response = await fetch(`${API_URL}/api/communications/${id}/approve`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) {
      setError("Could not approve this draft.");
      return;
    }
    await load(token);
  }

  async function send(id: number) {
    if (
      !token
      || !window.confirm(
        "Send this approved email via Resend? In test mode, it goes only to your configured test recipient.",
      )
    ) return;
    setError("");
    setNotice("");
    setSendingId(id);
    try {
      const response = await fetch(`${API_URL}/api/communications/${id}/send`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        const result = await response.json().catch(() => null);
        throw new Error(result?.detail || "Email could not be sent.");
      }
      const result = await response.json();
      await load(token);
      setNotice(
        result.test_mode
          ? `Test email sent to ${result.delivered_to}.`
          : `Email sent to ${result.delivered_to}.`,
      );
    } catch (sendError) {
      setError(sendError instanceof Error ? sendError.message : "Email could not be sent.");
    } finally {
      setSendingId(null);
    }
  }

  async function testWooConnection() {
    if (!token) return;
    setError("");
    setNotice("");
    setTestingWooConnection(true);
    try {
      const response = await fetch(`${API_URL}/api/woocommerce/test-connection`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      const result = await response.json().catch(() => null);
      if (!response.ok) {
        throw new Error(result?.detail || "WooCommerce connection check failed.");
      }
      setNotice("WooCommerce API connection succeeded.");
    } catch (connectionError) {
      setError(
        connectionError instanceof Error
          ? connectionError.message
          : "WooCommerce connection check failed.",
      );
    } finally {
      setTestingWooConnection(false);
    }
  }

  if (!token) {
    return (
      <main className="login-page">
        <form className="login-card" onSubmit={signIn}>
          <div className="brand login-brand">WC CRM</div>
          <p className="eyebrow">Admin portal</p>
          <h1>Sign in</h1>
          <label htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            autoComplete="username"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
          {error && <p className="error">{error}</p>}
          <button type="submit" disabled={loading}>
            {loading ? "Signing in..." : "Sign in"}
          </button>
        </form>
      </main>
    );
  }

  return (
    <main>
      <aside>
        <div className="brand">WC CRM</div>
        {["Customers", "Orders", "Approvals", "Sync"].map((item) => (
          <button className={active === item ? "nav active" : "nav"} key={item} onClick={() => setActive(item)}>
            {item}
          </button>
        ))}
      </aside>
      <section className="content">
        <header>
          <div>
            <p className="eyebrow">Demo Store</p>
            <h1>{active}</h1>
          </div>
          <button className="logout" onClick={() => setToken(null)}>Sign out</button>
        </header>
        {error && <p className="error">{error}</p>}
        {notice && <p className="notice">{notice}</p>}

        {active === "Customers" && (
          <div className="grid">
            {customers.map((customer) => (
              <article className="card" key={customer.id}>
                <div className="avatar">{customer.name.slice(0, 1)}</div>
                <div>
                  <h2>{customer.name}</h2>
                  <p>{customer.email || "Guest customer"}</p>
                  <div className="metrics">
                    <span><strong>{customer.order_count}</strong> orders</span>
                    <span><strong>{customer.total_spent}</strong> spent</span>
                  </div>
                  <span className="segment">{customer.segment || "Unsegmented"}</span>
                </div>
              </article>
            ))}
          </div>
        )}

        {active === "Orders" && (
          <div className="order-list">
            {orders.length === 0 && <div className="empty">No orders have synced yet.</div>}
            {orders.map((order) => {
              const customer = customers.find((item) => item.id === order.customer_id);
              return (
                <article className="order-card" key={order.id}>
                  <div className="order-heading">
                    <div>
                      <p className="eyebrow">WooCommerce order</p>
                      <h2>#{order.woo_order_id}</h2>
                    </div>
                    <span className="badge">{order.crm_status.replaceAll("_", " ")}</span>
                  </div>
                  <div className="order-details">
                    <span>Customer: <strong>{customer?.name || "Guest / unmatched"}</strong></span>
                    <span>Total: <strong>{order.total} {order.currency}</strong></span>
                    <span>Woo status: <strong>{order.woo_status}</strong></span>
                    {order.tracking_info && <span>Tracking: <strong>{order.tracking_info}</strong></span>}
                  </div>
                </article>
              );
            })}
          </div>
        )}

        {active === "Approvals" && (
          <div className="messages">
            {communications.map((message) => {
              const recipient = customers.find(
                (customer) => customer.id === message.customer_id,
              )?.email;
              return (
                <article className="message" key={message.id}>
                  <div>
                    <span className={`badge ${message.status}`}>{message.status}</span>
                    <h2>{message.subject}</h2>
                    <p className="recipient">To: {recipient || "No email address"}</p>
                    <pre>{message.body}</pre>
                    {message.sent_at && (
                      <p className="sent-at">
                        Sent {new Date(message.sent_at).toLocaleString()}
                      </p>
                    )}
                  </div>
                  <div className="message-actions">
                    {(message.status === "draft" || message.status === "failed") && (
                      <button onClick={() => approve(message.id)}>
                        {message.status === "failed" ? "Review & re-approve" : "Approve draft"}
                      </button>
                    )}
                    {message.status === "approved" && (
                      <button
                        onClick={() => void send(message.id)}
                        disabled={sendingId !== null || !recipient}
                        title={!recipient ? "A customer email address is required" : undefined}
                      >
                        {sendingId === message.id ? "Sending..." : "Send email"}
                      </button>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}

        {active === "Sync" && (
          <div className="empty">
            <h2>WooCommerce connection</h2>
            <p>
              Verify the API credentials configured on the backend. Credentials are never
              sent to the browser or returned by this check.
            </p>
            <button
              className="primary-action"
              onClick={testWooConnection}
              disabled={testingWooConnection}
            >
              {testingWooConnection ? "Checking..." : "Test WooCommerce connection"}
            </button>
          </div>
        )}
      </section>
    </main>
  );
}

