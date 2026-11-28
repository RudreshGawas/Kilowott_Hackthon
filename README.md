# WooCommerce CRM

AI-assisted CRM for WooCommerce, implementing the vertical slice:
WooCommerce webhook -> CRM customer/order update -> AI draft -> human approval -> outbound-ready message.

## Stack

- FastAPI, SQLAlchemy, PostgreSQL
- Next.js and React
- Redis and background-job hooks
- Docker Compose
- pytest and GitHub Actions

## Quick start

1. Create a Supabase project and choose its **Session pooler** connection string (recommended for the app).
2. Copy `.env.example` to `.env`, replace the Supabase project reference, region, and URL-encoded database password, then set WooCommerce and optional AI credentials.
3. Run `docker compose up --build`.
4. Open `http://localhost:3000`.
5. Open API docs at `http://localhost:8000/docs`.
6. Create an admin using `docker compose exec backend python -m app.create_admin`.
7. Run `docker compose exec backend python -m app.seed`.
8. Sign in at `http://localhost:3000` using the admin account.

The backend uses Supabase PostgreSQL through SQLAlchemy/asyncpg. Supabase connections require TLS; the backend enables it automatically. If you use Supabase's transaction pooler on port `6543`, asyncpg's prepared-statement cache is disabled for compatibility. Keep the database URL only in `.env`; never put it in frontend variables or commit it. The local SQLite fallback remains available when running the backend directly without `DATABASE_URL`.
Set `JWT_SECRET_KEY` in `.env` to a unique random value before logging in. The admin creation command prompts for the email and password without storing credentials in source files.
The CRM APIs require a bearer token. The signed-in admin's store scope is taken from the database, and approval records use that admin's account email.

To create the database tables manually, open the Supabase SQL Editor and run [`supabase/schema.sql`](./supabase/schema.sql). The backend also creates missing tables on startup.
The schema enables Row Level Security without client-facing policies; connect only from the trusted backend using the database connection string. The API does not yet implement user authentication, so do not expose it publicly until that is added.

## Endpoints

- `GET /health`
- `GET /ready`
- `GET /api/customers`
- `GET /api/orders`
- `POST /api/webhooks/woocommerce`
- `GET /api/communications`
- `POST /api/communications/draft?customer_id=1&order_id=1`
- `POST /api/communications/{id}/approve`

Webhook requests require `X-WC-Webhook-Signature` and the configured `WOO_WEBHOOK_SECRET`.

## MVP boundaries

The MVP is single-store, uses Google Gemini Free API for AI drafts when `GEMINI_API_KEY` is configured, and falls back to a deterministic communication template. It keeps the admin approval gate. Multi-store authentication, WhatsApp, and RBAC are deferred.
