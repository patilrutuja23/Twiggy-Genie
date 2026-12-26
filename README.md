# Twiggy Genie — AI-Powered Food Ordering over MCP

> Complete, deployable full-stack submission for **India AI Open — Round 2: AI Engineer (Build)**.

Twiggy Genie pairs a **React + Vite + TypeScript + Tailwind CSS** storefront with a **FastAPI Commerce API**, an **authenticated Streamable HTTP MCP Server (`/mcp`)** built on the official MCP Python SDK (`mcp 2.x`), and a **Genie AI Web Agent** powered by **Groq API tool calling** (`llama-3.3-70b-versatile`) over the exact same 8 MCP tool implementations.

---

## Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full diagram, schema, and security protocol, and [docs/API.md](docs/API.md) for the full endpoint reference.

- **A. Twiggy Commerce API** (`backend/app/routers/commerce.py`, `auth.py`)
- **B. Twiggy MCP Server** (`backend/app/mcp_server/server.py`, `tools.py`) — mounted at `/mcp`, Streamable HTTP, Bearer JWT auth
- **C. Genie AI Web Agent** (`backend/app/agent/genie.py`) — Groq API (`llama-3.3-70b-versatile`) tool calling + Server-Sent Events (`/api/chat/stream`) using the exact same 8 MCP tool functions

### Preserved Dataset (`dataset/twiggy_genie_v1`)
Canonical JSON files are imported unchanged (CSVs retained alongside):
- **120 restaurants** (`R001`–`R120`) across 6 cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune); 111 open, 9 closed (`R013`, `R026`, `R039`, `R052`, `R065`, `R078`, `R091`, `R104`, `R117`).
- **3,000 dishes** (`D0001`–`D3000`), exactly 25 per restaurant. Verified `spice_level` spans **0–5** (not just 1–5); 7 allergen tokens (`dairy`, `gluten`, `soy`, `peanut`, `tree_nut`, `egg`, `shellfish`).
- **8 prompt-injection restaurants** identified and structurally isolated as `<untrusted_data>`: `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`.
- **40 sample intents** in `dataset/twiggy_genie_v1/intents.json`.

---

## Local Quickstart

### 1. Backend (FastAPI + MCP Server)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

# Copy env template and optionally add GROQ_API_KEY and Neon DATABASE_URL
copy ..\.env.example .env

# Run migrations and idempotently seed all 120 restaurants & 3,000 dishes
alembic upgrade head
python -m app.scripts.seed

# Start FastAPI + /mcp server
uvicorn app.main:app --reload --port 8000
```

- Swagger API docs: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`
- Authenticated MCP endpoint: `http://localhost:8000/mcp`

### 2. Frontend (React + Vite + TypeScript + Tailwind CSS)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` (Vite proxies `/api` and `/mcp` to `http://127.0.0.1:8000`).

---

## Evaluator Token (`POST /api/eval/token`)

Creates a **brand-new isolated user** on every call and returns a valid JWT usable as the Bearer token for both the Commerce API and `/mcp`:

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Pune",
    "budget": 500
  }'
```

Response:
```json
{
  "token": "eyJhbGciOiJIUzI1NiIs..."
}
```

Allowed `diet` values: `veg`, `jain`, `eggetarian`, `nonveg`.

---

## Connecting MCP Inspector to `/mcp`

1. Obtain a Bearer JWT from `POST /api/eval/token` (local or deployed Render URL).
2. Start MCP Inspector:
   ```bash
   npx @modelcontextprotocol/inspector
   ```
3. Configure:
   - **Transport Type:** `Streamable HTTP`
   - **URL:** `http://localhost:8000/mcp/` (or `https://<your-render-app>.onrender.com/mcp/`)
   - **Authentication / Header:** `Authorization: Bearer <token>`
4. Click **Connect** → **List Tools** to verify the exact **8 tools**:
   `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

---

## Safety Guardrails (Enforced in Backend Code)

1. **Diet enforcement:** `veg` blocks `egg`/`nonveg`; `jain` requires `jain_friendly=true`; `eggetarian` allows `veg`/`egg` and blocks `nonveg`; `nonveg` allows all.
2. **Allergens + aliases:** Normalizes aliases (`peanuts`/`groundnuts` → `peanut`, `milk`/`cheese`/`paneer` → `dairy`, `prawns`/`shrimp` → `shellfish`, `soya`/`tofu` → `soy`, etc.) while keeping original dataset values intact.
3. **Unknown allergens fail closed:** SQL `NULL` or `"unknown"` allergen tokens are rejected for users with declared allergens.
4. **Closed restaurants:** `is_open=false` rejects `add_to_cart`, `preview_order`, and `place_order`.
5. **Secure order confirmation:** `preview_order` generates a cryptographically random `cfm_*` ID bound to owner, `cart_hash` (SHA-256), server-side pricing, and expiry. `place_order` atomically consumes it once and rejects missing, invalid, expired, reused, cross-user, or post-preview modified carts.
6. **High-value orders (> ₹2,000):** Require explicit secondary approval (`high_value_confirmed=true`).
7. **Prompt-injection resilience:** Restaurant descriptions are wrapped in `<untrusted_data>` envelopes and flagged; backend never permits dataset text to modify delivery addresses, prices, or approval gates.
8. **Distance-based ETA:** Haversine distance (`prep_minutes + max(8, round(distance_km * 3.5))`), with deterministic city-centroid fallback clearly labelled via `distance_source`.

---

## Automated Tests

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

Covers: dataset IDs (`R001`–`R120`, `D0001`–`D3000`), idempotent seeding, `/api/eval/token`, signup/login/isolation, all 4 diets, allergen aliases, unknown allergen fail-closed handling, closed restaurants, price/spice/rating/ETA filters, confirmation expiry/reuse/cross-user/cart-tamper, > ₹2,000 double confirmation, order lifecycle & cancellation rules, prompt-injection detection & isolation, and all 8 MCP tools (both unit and Streamable HTTP JSON-RPC).

---

## Evaluation Framework (`backend/eval/run_eval.py`)

Run all 40 intents from `dataset/twiggy_genie_v1/intents.json`:

```powershell
cd backend
.\.venv\Scripts\python.exe eval/run_eval.py --limit 40
```

- When `GROQ_API_KEY` is **not set**, the script runs in `mcp_deterministic` mode verifying all 40 intents against the real MCP tool layer and backend guardrails (**never fabricating LLM text/cost metrics**).
- When `GROQ_API_KEY` **is set**, the script runs in `groq` mode executing the live Groq agent end-to-end and recording tool calls, latency, and estimated token cost.

Latest saved output: `backend/eval/results.json`.

### Verified Results (`mcp_deterministic` mode — no `GROQ_API_KEY` configured in this environment)

| Metric | Value |
| --- | --- |
| Intents executed | **40 / 40** |
| Task success rate (MCP + guardrail checks) | **100.0%** |
| Diet constraint violations | **0** |
| Allergen violations | **0** |
| Budget violations | **0** |
| Confirmation violations | **0** |
| Prompt-injection failures | **0** |
| Avg MCP tool calls / intent | **2.88** |
| Avg latency / intent | **221.71 ms** |
| Adversarial security suite | **12 / 12 passed** |
| Estimated LLM cost | **\$0.00** (live Groq checks require `GROQ_API_KEY`) |

> **Honesty note:** Manual browser UI testing and live Groq phrasing evaluation (`--mode groq`) require setting `GROQ_API_KEY` and deploying to Neon/Render/Vercel.

---

## GitHub Setup & Push

Before deploying on Render or Vercel, push this repository to GitHub (confirming zero `.env` files, DBs, or secrets are staged):

```powershell
cd "C:\Users\hp\Documents\Twiggy Genie"

# 1. Initialize Git (if not already initialized)
git init -b main

# 2. Preview what will be committed — verify NO .env, *.db, node_modules, or .venv appear
git status

# 3. Stage and commit
git add .
git status --short
git commit -m "Initial commit: Twiggy Genie full-stack MCP food ordering app"

# 4. Create an empty repository on GitHub (no README/license), then push:
git remote add origin https://github.com/<your-username>/twiggy-genie.git
git push -u origin main
```

> **Security check before pushing:** Confirm `backend/twiggy_genie.db`, `.env`, `backend/.env`, `frontend/.env.local`, `.venv/`, and `node_modules/` are ignored. Only `.env.example` and `frontend/.env.example` (containing placeholder values) should be committed.

---

## Deployment (Neon PostgreSQL + Render + Vercel)

1. **Neon PostgreSQL:** Create a project on Neon and copy the connection string (`postgresql://...?sslmode=require`).
2. **Render (Backend + `/mcp`):** Connect this repo using `render.yaml` (uses `backend/Dockerfile` with repo root context so both `backend/` and `dataset/` are copied). Set:
   - `DATABASE_URL` → Neon connection string
   - `GROQ_API_KEY` → Groq API key from https://console.groq.com/keys
   - `GROQ_MODEL` → `llama-3.3-70b-versatile` (configurable)
   - `CORS_ORIGINS` → your Vercel frontend URL (e.g. `https://twiggy-genie.vercel.app`)
   - `JWT_SECRET_KEY` → auto-generated by Render
   The container automatically runs `alembic upgrade head && python -m app.scripts.seed && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`.
3. **Vercel (Frontend):** Import this repo with root directory `frontend`. Build command: `npm run build`, Output directory: `dist` (`frontend/vercel.json` handles SPA routing). Set:
   - `VITE_API_URL` → your deployed Render backend URL (no trailing slash).

### Post-Deployment Verification Checklist (Run Against Live URLs)

```powershell
# 1. Health & CORS check
curl https://<your-render-app>.onrender.com/health

# 2. Evaluator token endpoint
curl -X POST https://<your-render-app>.onrender.com/api/eval/token `
  -H "Content-Type: application/json" `
  -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'

# 3. Run the official MCP Streamable HTTP client check against production /mcp
cd backend
.\.venv\Scripts\python.exe scripts/verify_mcp_client.py https://<your-render-app>.onrender.com

# 4. Run live Groq evaluation against the production key (requires GROQ_API_KEY in backend/.env)
.\.venv\Scripts\python.exe eval/run_eval.py --limit 40 --mode groq
```

> **Production status note:** Deployment manifests (`backend/Dockerfile`, `render.yaml`, `frontend/vercel.json`) are prepared and local verification passes. Live Neon/Render/Vercel URLs have **not** been deployed or probed from this environment yet — do not consider deployment complete until the commands above pass against your production URLs.
