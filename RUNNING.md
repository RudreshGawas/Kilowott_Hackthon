# RelateIQ — How to Run the Project

## Prerequisites

- **Docker Desktop** (recommended) — runs PostgreSQL, Redis, backend, worker, and frontend
- **OR** local runtimes:
  - Python 3.12+ (backend)
  - Node.js 18+ (frontend)
  - Redis (for webhook queue)
- **WooCommerce store** with REST API keys (Consumer Key & Consumer Secret)
- **Google Gemini API key** (for AI agents)

---

## Option 1: Run with Docker Compose (Recommended)

### Step 1: Configure environment

Create a `.env` file in the project root:

```bash
# WooCommerce
WOO_BASE_URL=https://your-store.com
WOO_CONSUMER_KEY=ck_your_consumer_key
WOO_CONSUMER_SECRET=cs_your_consumer_secret
WOO_WEBHOOK_SECRET=your_webhook_secret
WOO_ALLOW_INSECURE_HTTP=false

# Redis
REDIS_URL=redis://redis:6379/0

# Database (Docker internal)
DATABASE_URL=postgresql://postgres:postgres@db:5432/crm

# Google Gemini (AI features)
GEMINI_API_KEY=your_gemini_api_key

# Resend (email sending)
RESEND_API_KEY=your_resend_api_key
RESEND_FROM_EMAIL=noreply@your-domain.com
RESEND_TEST_EMAIL=test@your-domain.com

# JWT
JWT_SECRET=your_jwt_secret
JWT_ALGORITHM=HS256
JWT_EXPIRATION_MINUTES=60

# Frontend
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

### Step 2: Start all services

```bash
docker-compose up -d
```

This starts:
- **PostgreSQL** (port 5432)
- **Redis** (port 6379)
- **Backend API** (port 8000)
- **Worker** (background queue processor)
- **Frontend** (port 3000)

### Step 3: Access the app

- **Frontend:** http://localhost:3000
- **Backend API docs:** http://localhost:8000/docs
- **Backend health:** http://localhost:8000/health

### Step 4: Connect WooCommerce

1. Open http://localhost:3000
2. Sign in (create an account or use existing credentials)
3. Go to **Settings → Integrations**
4. Click **Test Connection** to verify WooCommerce credentials
5. Click **Sync Data** to import customers and orders

### Step 5: Stop services

```bash
docker-compose down
```

---

## Option 2: Run Locally (Without Docker)

### Backend

```bash
cd backend

# Install dependencies
pip install -r requirements.txt

# Set environment variables (copy from .env example)
# Required: WOO_BASE_URL, WOO_CONSUMER_KEY, WOO_CONSUMER_SECRET,
#           GEMINI_API_KEY, DATABASE_URL, REDIS_URL

# Run the API server
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# In a separate terminal, run the worker
python -m app.worker
```

### Frontend

```bash
cd frontend

# Install dependencies
npm install

# Set environment variable
echo "NEXT_PUBLIC_API_BASE_URL=http://localhost:8000" > .env.local

# Run the dev server
npm run dev
```

Frontend will be at http://localhost:3000

---

## Docker Compose with Local WordPress Store

If you want to run a local WooCommerce store alongside the CRM:

```bash
docker-compose -f docker-compose.local-store.yml up -d
```

This starts:
- **WordPress + WooCommerce** (port 8080)
- **MariaDB** for WordPress

Pre-configured WooCommerce keys are included in that compose file for the local store.

---

## Verification Checklist

| Check | Command / Action | Expected |
|-------|-----------------|----------|
| Backend health | `curl http://localhost:8000/health` | `{"status":"ok"}` |
| Backend ready | `curl http://localhost:8000/ready` | `{"status":"ready","database":"ok","queue":"ok"}` |
| Frontend loads | Open http://localhost:3000 | Login page |
| WooCommerce test | Settings → Integrations → Test Connection | "Connection succeeded" |
| Sync data | Settings → Integrations → Sync Data | Customers/orders imported |

---
