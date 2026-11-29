# RelateIQ — WooCommerce CRM: Features & Tech Stack

## Overview

RelateIQ is an AI-powered WooCommerce CRM that syncs customer and order data from your WooCommerce store, enables AI-assisted customer segmentation, churn scoring, automated communications, and human-in-the-loop email approvals.

## Features Implemented

### 1. WooCommerce Integration
- **Connection test** — Verify WooCommerce REST API credentials (Consumer Key / Consumer Secret) without exposing them to the browser.
- **Full data sync** — Pull customers and orders from WooCommerce into the local CRM database (SQLite for local dev, PostgreSQL via Docker).
- **Sync state tracking** — Tracks `last_modified_cursor` per resource so incremental syncs only fetch changed records.
- **Webhook ingestion** — Receives WooCommerce order webhooks (create/update) and enqueues them for processing.
- **Background worker** — Processes webhook queue (order status changes, new orders) via Redis-backed queue.

### 2. Customer Management
- **Customer directory** — Searchable list of all synced customers with name, email, phone, order count, lifetime spend, segment, and churn risk.
- **Customer 360 profile** — Dedicated page per customer showing:
  - Avatar, name, email, phone
  - Metrics: total orders, lifetime value, segment, churn risk
  - Order history table (filtered to that customer)
  - Communications history (messages sent to that customer)

### 3. Order Management
- **Global order list** — All synced orders with order number, customer, WooCommerce status, CRM status, total, and date.
- **Order detail page** — Full order summary:
  - Customer name & email (or guest)
  - Order total (formatted currency)
  - WooCommerce status & CRM status badges
  - Tracking info
  - Created & modified timestamps

### 4. AI-Powered Analytics
- **RFM Segmentation** — Segments customers by Recency, Frequency, Monetary value (POST `/api/analytics/segment`).
- **Churn Scoring** — Scores churn risk for every customer (POST `/api/analytics/churn`).
- **Daily Orchestrator** — Runs segmentation + churn + campaign proposals in one call (POST `/api/analytics/daily-orchestrator`).
- **Segment listing** — View all generated customer segments (GET `/api/analytics/segments`).

### 5. AI Agents
- **Order Support Agent** — Natural language queries about orders/customers. Generates an email reply draft using an LLM (GET/POST `/api/agents/order-support`).
- **Natural Language Query Agent** — Converts plain-English questions (e.g., "customers who spent over 5000") into filtered database results (POST `/api/agents/nl-query`).

### 6. Communications & Approval Queue
- **Draft creation** — Create email drafts linked to a customer and optional order (POST `/api/communications/draft`).
- **Approval workflow** — Drafts must be approved before sending (human-in-the-loop).
- **Send email** — Approved drafts are sent via Resend (test mode routes to configured test recipient).
- **Failed draft review** — Failed drafts can be reviewed and re-approved.

### 7. Dashboard
- **KPI cards** — Total customers, total orders, order revenue, total communications.
- **Recent orders table** — Latest 5 orders with customer, status, total, date.
- **Recent customers grid** — Latest 5 customers with avatar, name, email, metrics.
- **Integration setup** — Quick access to WooCommerce connection test & sync.

### 8. Settings / Integrations
- **WooCommerce connection status** — Connected / Not connected indicator.
- **Test connection** — Verify API credentials.
- **Sync data** — Trigger full WooCommerce sync.
- **Sync state table** — Per-resource last modified cursor and last run timestamp.

### 9. Authentication
- **Login page** — Email/password sign-in with JWT bearer token stored in localStorage.
- **Auth context** — Token, user email, login/logout state shared across the app.
- **Protected routes** — All CRM pages require authentication; unauthenticated users are redirected to `/login`.

## Tech Stack

### Backend
| Component | Technology | Purpose |
|-----------|-----------|---------|
| Framework | FastAPI (Python) | REST API server |
| Database | SQLAlchemy 2.0 + SQLite (dev) / PostgreSQL (Docker) | ORM & data storage |
| Migrations | Alembic | Database schema migrations |
| Queue | Redis | Webhook & sync job queue |
| Worker | Python background worker | Processes webhook queue |
| HTTP client | httpx | WooCommerce API calls |
| JWT | python-jose | Authentication tokens |
| Password hashing | passlib + bcrypt | Secure password storage |
| Email | Resend (via API) | Sending customer emails |
| LLM | Google Gemini | AI agent responses & NL queries |
| Container | Docker + Docker Compose | Full-stack deployment |

### Frontend
| Component | Technology | Purpose |
|-----------|-----------|---------|
| Framework | Next.js 16 (App Router, Turbopack) | React frontend |
| Styling | CSS Modules + custom CSS (`globals.css`) | UI styling |
| State | React hooks (useState, useEffect, useMemo) | Client-side state |
| Data fetching | Native `fetch` via typed API client | Backend API communication |
| Auth | localStorage + JWT | Persistent login session |
| Icons | Inline SVG icons | UI iconography |
| Configuration | `next.config.js`, `tsconfig.json` | Build & path aliases (`@/*`) |

### Infrastructure
| Component | Technology | Purpose |
|-----------|-----------|---------|
| Orchestration | Docker Compose | Multi-service deployment |
| Database | PostgreSQL 16 (Docker) | Production database |
| Cache/Queue | Redis 7 (Docker) | Webhook & sync queue |
| WordPress/WooCommerce | WordPress + WooCommerce (Docker) | Local dev store |

## AI Features Used

### 1. Order Support Agent
- **Endpoint:** `POST /api/agents/order-support`
- **AI model:** Google Gemini (`gemini.py` backend integration)
- **Function:** Takes a natural language question about an order or customer, optionally with `customer_id` and `order_id` parameters. Uses tool calls to fetch customer/order data from the database, then generates a professional email reply draft.
- **Output:** `reply` (subject, body, model used) + `tool_calls` (which DB tools were invoked).

### 2. Natural Language Query Agent
- **Endpoint:** `POST /api/agents/nl-query`
- **AI model:** Google Gemini
- **Function:** Converts plain-English questions (e.g., "customers who spent over 5000", "pending orders over 100") into structured database filters. Returns parsed query type, filters, limit, sort order, and matching results as a dynamic table.
- **Output:** `count`, `results` (array of row objects), `parsed_filters` (query_type, filters, limit, order_by, order_desc).

### 3. Analytics AI
- **RFM Segmentation** (`POST /api/analytics/segment`) — AI-assisted customer segmentation logic.
- **Churn Scoring** (`POST /api/analytics/churn`) — AI-assisted churn risk scoring.
- **Daily Orchestrator** (`POST /api/analytics/daily-orchestrator`) — Combined segmentation + churn + campaign proposal generation (winback & welcome campaigns).

### 4. Backend AI Module
- **File:** `backend/app/gemini.py` — Wraps Google Gemini LLM calls for agent responses and NL query parsing.
- **File:** `backend/app/agents.py` — Implements the order support and NL query agent logic with tool calling.

## API Endpoints Summary

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/ready` | Readiness check (DB + Redis) |
| POST | `/api/auth/login` | Sign in |
| GET | `/api/auth/me` | Get current user |
| POST | `/api/woocommerce/test-connection` | Test WooCommerce API |
| POST | `/api/woocommerce/sync` | Sync WooCommerce data |
| GET | `/api/woocommerce/sync-status` | Get sync state |
| GET | `/api/customers` | List customers |
| GET | `/api/customers/{id}` | Get customer detail |
| GET | `/api/orders` | List orders |
| GET | `/api/orders/{id}` | Get order detail |
| GET | `/api/communications` | List communications |
| POST | `/api/communications/draft` | Create email draft |
| POST | `/api/communications/{id}/approve` | Approve draft |
| POST | `/api/communications/{id}/send` | Send approved email |
| POST | `/api/analytics/segment` | RFM segmentation |
| POST | `/api/analytics/churn` | Churn scoring |
| POST | `/api/analytics/daily-orchestrator` | Full analytics run |
| GET | `/api/analytics/segments` | List segments |
| POST | `/api/agents/order-support` | Order support AI agent |
| POST | `/api/agents/nl-query` | Natural language query AI agent |

## Frontend Routes

| Route | Page |
|-------|------|
| `/` | Dashboard (KPIs, recent orders/customers, sync) |
| `/login` | Sign in |
| `/customers` | Customer directory |
| `/customers/[id]` | Customer 360 profile |
| `/orders` | Order list |
| `/orders/[id]` | Order detail |
| `/segments` | Customer segments |
| `/communications` | Message history |
| `/approvals` | Approve/send drafts |
| `/assistant` | AI agent queries |
| `/settings/integrations` | WooCommerce test & sync |
