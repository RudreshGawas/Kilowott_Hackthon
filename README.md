# WooCommerce CRM

Demo Video : https://drive.google.com/file/d/1wT9clmKWtq9280sUSYrYjd-qWQAVWgZh/view?usp=drive_link
video Link containing full project walkthrough

AI-assisted CRM for WooCommerce, implementing the vertical slice:
WooCommerce webhook -> CRM customer/order update -> AI draft -> human approval -> outbound-ready message.

## Stack

- FastAPI, SQLAlchemy, PostgreSQL
- Next.js and React
- Redis Streams webhook queue and background worker
- Docker Compose
- pytest and GitHub Actions

## Quick start

1. Create a Supabase project and open **Connect → Session pooler**.
2. Copy `.env.example` to `.env`, then copy the complete Session pooler URI from Supabase into `DATABASE_URL`. Do not construct the pooler hostname or username yourself. Replace only the password placeholder and percent-encode reserved password characters; set WooCommerce and optional AI credentials too.
3. Run `docker compose up --build`.
4. Open `http://localhost:3000`.
5. Open API docs at `http://localhost:8000/docs`.
6. Create an admin using `docker compose exec backend python -m app.create_admin`.
7. Run `docker compose exec backend python -m app.seed`.
8. Sign in at `http://localhost:3000` using the admin account.

The backend uses Supabase PostgreSQL through SQLAlchemy/asyncpg. Supabase connections require TLS; the backend enables it automatically. Use the Session pooler for persistent backends on IPv4-only networks; Supabase's direct database endpoint may require IPv6 or the IPv4 add-on. If using the transaction pooler on port `6543`, asyncpg's prepared-statement cache is disabled for compatibility. Keep the database URL only in `.env`; never put it in frontend variables or commit it. The local SQLite fallback remains available when running the backend directly without `DATABASE_URL`.
Set `JWT_SECRET_KEY` in `.env` to a unique random value before logging in. The admin creation command prompts for the email and password without storing credentials in source files.
The CRM APIs require a bearer token. The signed-in admin's store scope is taken from the database, and approval records use that admin's account email.

To create the database tables manually, open the Supabase SQL Editor and run [`supabase/schema.sql`](./supabase/schema.sql). The backend also creates missing tables on startup.
The schema enables Row Level Security without client-facing policies; connect only from the trusted backend using the database connection string. CRM APIs require a bearer token, so keep `JWT_SECRET_KEY` private and use HTTPS when exposing the API.

## Endpoints

- `GET /health`
- `GET /ready`
- `GET /api/customers`
- `GET /api/orders`
- `POST /api/woocommerce/test-connection`
- `POST /api/webhooks/woocommerce`
- `GET /api/communications`
- `POST /api/communications/draft?customer_id=1&order_id=1`
- `POST /api/communications/{id}/approve`
- `POST /api/communications/{id}/send`

Webhook requests require `X-WC-Webhook-Signature` and the configured `WOO_WEBHOOK_SECRET`.
The webhook endpoint validates the signature and enqueues the event; the worker updates CRM records and creates drafts asynchronously. `docker compose up --build` starts the worker automatically. Use `docker compose logs -f worker` to inspect processing and retries. Redis persistence is enabled with AOF and a named volume. `/ready` reports unavailable if Redis cannot be reached.

### Connect WooCommerce

For a free local test store, start the local WordPress services with `docker compose -f docker-compose.yml -f docker-compose.local-store.yml up --build`. Open `http://localhost:8080`, complete WordPress setup, then install and activate the free WooCommerce plugin. Set WordPress permalinks to **Post name** so the WooCommerce REST API routes resolve; the local Compose overlay enables Apache overrides for WordPress rewrite rules. Local-only development credentials are isolated to the local MariaDB container; do not reuse them outside this setup. The local Compose overlay uses Docker Desktop's `host.docker.internal` gateway and enables HTTP only for that local test connection.

In WordPress, generate read-only REST API credentials under **WooCommerce → Settings → Advanced → REST API**. Put the Consumer Key and Consumer Secret in the backend `.env` as `WOO_CONSUMER_KEY` and `WOO_CONSUMER_SECRET`; the local Compose overlay sets `WOO_BASE_URL` to the local WordPress service through Docker Desktop's host gateway. Then use **Sync → Test WooCommerce connection** in the dashboard. The check is read-only and does not import data or expose credentials.

To test inbound webhooks locally, create order created/updated and customer created/updated webhooks in WooCommerce. Use `http://backend:8000/api/webhooks/woocommerce` as the delivery URL and the same `WOO_WEBHOOK_SECRET` value as the webhook secret. This internal URL works only between these local containers. A hosted WooCommerce store instead requires a publicly reachable HTTPS backend URL.

Order updates are deduplicated and stale modifications are ignored. If Redis is unavailable, the webhook endpoint returns `503` so WooCommerce can retry. Successfully processed queue entries are acknowledged and removed; failed entries remain pending for worker retry. Transitions into `processing`, `on-hold`, `completed`, or `failed` create a communication draft when the customer has an email address. Drafts appear in **Approvals**; approval alone does not send an email.

## MVP boundaries

The MVP is single-store, uses Google Gemini Free API for AI drafts when `GEMINI_API_KEY` is configured, and falls back to a deterministic communication template. For Resend testing without owning a domain, set `RESEND_API_KEY` and your Resend account email as `RESEND_TEST_RECIPIENT` in the backend `.env`; the default `EMAIL_FROM=onboarding@resend.dev` and `RESEND_TEST_MODE=true` route every test message only to that recipient, never to the CRM customer's address. An admin must approve the message and then explicitly choose **Send email**. The API checks the approved content hash, claims the message before sending, uses a provider idempotency key, and records delivery attempts. Failed sends require review and re-approval before retry. To send to actual customers later, verify a domain with Resend and set `RESEND_TEST_MODE=false` and `EMAIL_FROM` to an address on that domain. Multi-store authentication, WhatsApp, and RBAC are deferred.
