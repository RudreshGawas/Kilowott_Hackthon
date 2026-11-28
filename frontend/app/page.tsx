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
};

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function Home() {
  const [token, setToken] = useState<string | null>(null);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [communications, setCommunications] = useState<Communication[]>([]);
  const [active, setActive] = useState("Customers");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function load(accessToken: string) {
    const headers = { Authorization: `Bearer ${accessToken}` };
    const [customerResponse, communicationResponse] = await Promise.all([
      fetch(`${API_URL}/api/customers`, { headers }),
      fetch(`${API_URL}/api/communications`, { headers }),
    ]);
    if (customerResponse.status === 401 || communicationResponse.status === 401) {
      setToken(null);
      throw new Error("Your session expired. Please sign in again.");
    }
    if (!customerResponse.ok || !communicationResponse.ok) {
      throw new Error("Could not load CRM data. Check that the API is available.");
    }
    setCustomers(await customerResponse.json());
    setCommunications(await communicationResponse.json());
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

        {active === "Approvals" && (
          <div className="messages">
            {communications.map((message) => (
              <article className="message" key={message.id}>
                <div>
                  <span className={`badge ${message.status}`}>{message.status}</span>
                  <h2>{message.subject}</h2>
                  <pre>{message.body}</pre>
                </div>
                {message.status === "draft" && (
                  <button onClick={() => approve(message.id)}>Approve draft</button>
                )}
              </article>
            ))}
          </div>
        )}

        {active !== "Customers" && active !== "Approvals" && (
          <div className="empty">
            <h2>{active}</h2>
            <p>This vertical slice is ready to connect to the next workflow.</p>
          </div>
        )}
      </section>
    </main>
  );
}

