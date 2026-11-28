# Project conventions

- Python: FastAPI, async SQLAlchemy, Pydantic schemas.
- Frontend: Next.js App Router and TypeScript.
- Every stored WooCommerce record is scoped to `store_id`.
- Customer identity is `woo_customer_id`, never email.
- Webhook handlers must verify HMAC, deduplicate delivery IDs, and reject stale WooCommerce modifications.
- LLM output must be schema validated. LLMs may never generate SQL or send messages directly.
- Communication drafts require the approval endpoint before sending.
- Prefer existing models and repositories; keep WooCommerce mapping inside `app/woocommerce.py`.
