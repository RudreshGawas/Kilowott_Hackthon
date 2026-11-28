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

1. Copy `.env.example` to `.env` and set WooCommerce and optional AI credentials.
2. Run `docker compose up --build`.
3. Open `http://localhost:3000`.
4. Open API docs at `http://localhost:8000/docs`.
5. Run `docker compose exec backend python -m app.seed`.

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

The MVP is single-store, uses a deterministic communication template as the local fallback, and keeps the admin approval gate. Claude integration can replace the fallback draft implementation once credentials are provided. Multi-store authentication, WhatsApp, and RBAC are deferred.
