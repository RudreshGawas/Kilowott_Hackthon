"use client";

import { useEffect, useState } from "react";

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
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [communications, setCommunications] = useState<Communication[]>([]);
  const [active, setActive] = useState("Customers");

  async function load() {
    const [customerResponse, communicationResponse] = await Promise.all([
      fetch(`${API_URL}/api/customers`),
      fetch(`${API_URL}/api/communications`),
    ]);
    setCustomers(await customerResponse.json());
    setCommunications(await communicationResponse.json());
  }

  useEffect(() => {
    load();
  }, []);

  async function approve(id: number) {
    await fetch(`${API_URL}/api/communications/${id}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved_by: "Admin" }),
    });
    await load();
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
          <span className="status">Synced</span>
        </header>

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
                  <button onClick={() => approve(message.id)}>Approve &amp; send</button>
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

