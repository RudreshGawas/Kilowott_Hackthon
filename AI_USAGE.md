# AI Usage

Record AI-assisted development work here:

| Date | Tool | Task | Outcome and review |
|---|---|---|---|
| 2026-11-28 | Copilot | Initial monorepo scaffold and vertical slice | Generated application structure and reviewed against the implementation plan |
| 2026-11-28 | Gemini Free API | Communication draft generation | Planned integration with schema-validated JSON output and deterministic template fallback |
| 2026-11-29 | Kilo (Kilo-auto/free) | Added Analytics and Agents frontend pages | Added Analytics (segmentation, churn scoring, daily orchestrator, segments list) and Agents (order support agent, NL query agent) pages; nav icons and state wiring; typecheck and build pass |
| 2026-11-29 | Kilo (Kilo-auto/free) | Added customer detail pages | Made customer cards clickable; added Customer Detail route with profile, order history, and communications; added `phone` icon; typecheck and build pass |
| 2026-11-29 | Kilo (Kilo-auto/free) | Added order detail pages | Made order rows clickable; added Order Detail route with summary, statuses, tracking, timestamps; added `woo_modified_at` to Order type; typecheck and build pass |
| 2026-11-29 | Kilo (Kilo-auto/free) | Removed hardcoded seed data | Stripped `backend/app/seed.py` to `init_db()` only; cleared all seeded rows from `crm.db` (3 customers, 3 orders, 1 communication) |
| 2026-11-29 | Kilo (Kilo-auto/free) | Refactored frontend per FRONTEND_IMPLEMENTATION.md | Created shared types (`types/index.ts`), API client (`lib/api.ts`), format utils (`lib/format.ts`), icons (`components/ui/icons.tsx`), nav config, auth context, AppShell, Sidebar, Topbar, MobileNavigation; split monolithic page into routes: `/`, `/login`, `/customers`, `/customers/[id]`, `/orders`, `/orders/[id]`, `/segments`, `/communications`, `/approvals`, `/assistant`, `/settings/integrations`; fixed AppShell render-setState bug and API URL validation; typecheck and build pass |
| 2026-11-29 | Kilo (Kilo-auto/free) | Fixed backend Python 3.15/SQLAlchemy crash | Replaced `Optional[X]`/`X \| None` column annotations with plain types + `nullable=True` in `backend/app/models.py`; backend now starts and `/health`/`/ready` respond |
| 2026-11-29 | Kilo (Kilo-auto/free) | Fixed frontend login/app-shell bugs | Fixed "Failed to construct 'URL': Invalid URL" with URL validation + fallback in `lib/api.ts`; moved `router.replace("/login")` into `useEffect` in `AppShell.tsx` |
| 2026-11-29 | Kilo (Kilo-auto/free) | Docker stack deployment | `docker-compose up -d` running PostgreSQL, Redis, backend, worker, frontend; all `/health` and `/ready` checks pass |
| 2026-11-29 | Gemini API (gemini-3.8-flash) | AI agent endpoints tested | `POST /api/agents/order-support` and `POST /api/agents/nl-query` respond correctly; Gemini key loaded in container; temporary 503/timeout from Google rate limit (fallback to deterministic template works) |
| 2026-11-29 | Kilo (Kilo-auto/free) | Documentation and cleanup | Created `FEATURES.md` (all features, tech stack, AI features, API endpoints, routes) and `RUNNING.md` (Docker/local run instructions, env var reference, troubleshooting); deleted temporary files; committed all changes as `bbcc520` and pushed to GitHub |

Before submission, add:

- prompts used for implementation and research;
- generated code that was accepted or corrected;
- test failures found and fixed;
- LLM prompts used by the product;
- evaluation results against the 15-20 prompt set.

