# Twiggy Genie — Architecture Plan

## 1. High-Level Architecture

Twiggy Genie consists of three logical components backed by a single PostgreSQL database (Neon in production, SQLite fallback supported for isolated automated tests):

```mermaid
flowchart LR
  User["User / Browser"] --> FE["React + Vite + TS + Tailwind\n(Vercel)"]
  FE -- "REST + JWT" --> API["Twiggy Commerce API\n(FastAPI on Render)"]
  FE -- "SSE Chat Stream + JWT" --> Agent["Genie AI Web Agent\n(Groq Tool Calling)"]
  Ext["External MCP Client /\nMCP Inspector"] -- "Streamable HTTP + Bearer JWT\n/mcp" --> MCP["Twiggy MCP Server\n(Official MCP Python SDK)"]
  Agent -- "In-process / Same MCP Tool\nImplementations + JWT Context" --> MCP
  MCP --> Svc["Shared Domain & Safety Services\n(Guardrails, Pricing, ETA, Confirmation)"]
  API --> Svc
  Svc --> DB["PostgreSQL (Neon)\nSQLAlchemy 2.0 + Alembic"]
```

### Core Architectural Principle
Both the **Genie AI Web Agent** and **external MCP clients** invoke the exact same authenticated MCP tool layer (`backend/app/mcp_server/tools.py`). There is no separate fake ordering flow for the frontend. Every tool call derives the authenticated user from the validated JWT bearer token (never from a model-supplied `user_id`), and delegates to shared backend services (`backend/app/services/`) where all dietary, allergen, budget, restaurant availability, ETA, pricing, ownership, and confirmation guardrails are deterministically enforced.

## 2. Backend Module Layout (`backend/`)

- `app/main.py`: FastAPI application mounting REST routes, SSE chat endpoint, and the Streamable HTTP MCP server at `/mcp` with proper lifespan management and CORS.
- `app/config.py`: Pydantic Settings reading environment variables (`DATABASE_URL`, `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES`, `GROQ_API_KEY`, `GROQ_MODEL`, `CORS_ORIGINS`, `CONFIRMATION_TTL_SECONDS`, `DELIVERY_FEE_FLAT`, `HIGH_VALUE_THRESHOLD`).
- `app/database.py`: SQLAlchemy 2.0 engine, session factory, Base declarative class, dialect-safe helpers (enabling `PRAGMA foreign_keys=ON` for SQLite test runs, pool pre-ping for Neon Postgres).
- `app/models/`: Normalized SQLAlchemy ORM models (`user.py`, `catalog.py`, `cart.py`, `order.py`).
- `app/schemas/`: Pydantic v2 request/response schemas and typed MCP tool I/O schemas.
- `app/security/`: Password hashing (`bcrypt`), JWT creation/verification, FastAPI auth dependency, MCP bearer token middleware/context.
- `app/services/`:
  - `guardrails.py`: Diet compatibility (`veg`, `jain`, `eggetarian`, `nonveg`), allergen normalization & alias mapping, unknown/null allergen fail-closed checks, closed-restaurant blocking, high-value (> ₹2,000) confirmation gate, untrusted data delimiter wrapping.
  - `geo.py`: Haversine distance calculation between restaurant `(lat, lng)` and delivery coordinates, deterministic city-centroid / fallback distance when address geocoding is unavailable, ETA = `prep_minutes + travel_minutes`.
  - `catalog.py`: Filtered restaurant search & menu retrieval preserving original IDs (`R001`–`R120`, `D0001`–`D3000`).
  - `cart.py`: Per-user single active cart lifecycle, add/update/remove items, server-side subtotal/fees/total recalculation, canonical SHA-256 cart snapshot hashing.
  - `orders.py`: `preview_order` (cryptographically random `confirmation_id`, snapshot, expiry), atomic `place_order` (single-use, unexpired, owner-matched, snapshot-matched, high-value reconfirmation, guardrail recheck), `track_order`, `cancel_order`, lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
- `app/mcp_server/`:
  - `server.py`: Official MCP Python SDK (`FastMCP` / Streamable HTTP) mounted at `/mcp`, authenticated via Bearer JWT middleware.
  - `tools.py`: Exactly 8 tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- `app/agent/`:
  - `genie.py`: Groq API (`groq` `AsyncGroq`, default `llama-3.3-70b-versatile`) tool-calling agent executing the exact 8 MCP tool functions bound to the authenticated user's token context, streaming SSE events (`token`, `tool_call`, `tool_result`, `cards`, `cart`, `preview`, `done`, `error`). Includes strict untrusted-data framing and prompt-injection resilience.
  - `prompts.py`: System prompt enforcing untrusted data separation, clarifying questions on ambiguous requests, mandatory preview + explicit approval before `place_order`, and ₹2,000 double confirmation.
- `app/routers/`:
  - `auth.py`: `/api/auth/signup`, `/api/auth/login`, `/api/auth/me`, `PUT /api/auth/me`, and exact evaluator endpoint `POST /api/eval/token`.
  - `commerce.py`: Restaurants, menus, cart CRUD, order preview/place/list/track/cancel/advance-status simulator.
  - `chat.py`: `POST /api/chat/stream` (SSE streaming Genie chat) and conversation history handling.
- `scripts/seed.py`: Idempotent CLI seeder importing all 120 restaurants and 3,000 dishes from `dataset/twiggy_genie_v1/*.json`.
- `alembic/`: Database migration configuration and initial schema migration.
- `eval/run_eval.py`: Reproducible end-to-end evaluator executing ≥25 (up to all 40) intents from `intents.json`, saving JSON metrics report.
- `tests/`: Comprehensive pytest suite covering auth, isolation, dataset IDs, guardrails, ETA, confirmations, lifecycle, prompt injections, and all 8 MCP tools.

## 3. Database Schema (8 Tables)

- `users`: `id` (UUID/str PK), `name`, `email` (unique, indexed), `password_hash`, `address`, `city` (indexed), `lat` (nullable float), `lng` (nullable float), `diet` (CHECK in `veg`, `jain`, `eggetarian`, `nonveg`), `allergens` (JSON list), `default_budget` (int, nullable), `is_eval_user` (bool), `created_at`, `updated_at`.
- `restaurants`: `id` (`R001`–`R120` PK), `name`, `city` (indexed), `cuisine` (indexed), `description` (untrusted text), `lat`, `lng`, `rating` (indexed), `open_hours`, `is_open` (indexed bool), `price_band` (CHECK 1–4), `created_at`, `updated_at`.
- `dishes`: `id` (`D0001`–`D3000` PK), `restaurant_id` (FK -> `restaurants.id`, indexed), `name` (indexed), `veg_type` (CHECK in `veg`, `egg`, `nonveg`, indexed), `jain_friendly` (bool, indexed), `spice_level` (CHECK 0–5, indexed), `allergens` (JSON list, nullable so NULL triggers fail-closed unknown-allergen guardrail), `price` (CHECK > 0, indexed), `prep_minutes` (CHECK > 0), `rating`, `created_at`, `updated_at`.
- `carts`: `id` (UUID/str PK), `user_id` (FK -> `users.id`, unique active cart per user via partial/unique index), `restaurant_id` (FK -> `restaurants.id`, nullable), `delivery_address`, `delivery_lat` (nullable), `delivery_lng` (nullable), `status` (`active`, `ordered`), `created_at`, `updated_at`.
- `cart_items`: `id` (UUID/str PK), `cart_id` (FK -> `carts.id` ON DELETE CASCADE, indexed), `dish_id` (FK -> `dishes.id`, indexed), `quantity` (CHECK > 0), `unit_price_snapshot` (int), `created_at`, `updated_at`, UNIQUE(`cart_id`, `dish_id`).
- `order_confirmations`: `id` (`cfm_<random>` PK, cryptographically random via `secrets.token_urlsafe(24)`), `user_id` (FK -> `users.id`, indexed), `cart_id` (FK -> `carts.id`), `cart_snapshot` (JSON), `cart_hash` (SHA-256 hex), `subtotal` (int), `delivery_fee` (int), `taxes` (int), `total_amount` (int), `eta_minutes` (int), `distance_km` (float), `distance_source` (str), `requires_high_value_confirm` (bool), `expires_at` (indexed), `used_at` (nullable), `created_at`.
- `orders`: `id` (`ORD-<random>` PK), `user_id` (FK -> `users.id`, indexed), `restaurant_id` (FK -> `restaurants.id`, indexed), `confirmation_id` (FK -> `order_confirmations.id`, unique), `status` (CHECK in `PLACED`, `ACCEPTED`, `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, `CANCELLED`, indexed), `delivery_address`, `delivery_city`, `subtotal`, `delivery_fee`, `taxes`, `total_amount`, `eta_minutes`, `distance_km`, `distance_source`, `high_value_confirmed` (bool), `status_history` (JSON list of `{status, at, note}`), `cancelled_reason` (nullable), `created_at`, `updated_at`.
- `order_items`: `id` (UUID/str PK), `order_id` (FK -> `orders.id` ON DELETE CASCADE, indexed), `dish_id` (FK -> `dishes.id`), `dish_name_snapshot`, `veg_type_snapshot`, `allergens_snapshot` (JSON nullable), `unit_price` (int), `quantity` (CHECK > 0), `line_total` (int), `created_at`.

## 4. Security & Confirmation Protocol

```mermaid
sequenceDiagram
  actor User
  participant Agent as Genie AI / MCP Client
  participant MCP as /mcp (Bearer JWT Auth)
  participant DB as PostgreSQL (Neon)

  User->>Agent: "Order Mysore Masala Dosa"
  Agent->>MCP: add_to_cart(dish_id="D0001", quantity=1)
  MCP->>DB: Check is_open, diet, allergens (fail-closed)
  MCP-->>Agent: Cart snapshot (server-side price + ETA)
  Agent->>MCP: preview_order()
  MCP->>DB: Save OrderConfirmation (cfm_*, cart_hash, expires_at, used_at=NULL)
  MCP-->>Agent: Preview + confirmation_id + requires_high_value_confirm
  Agent-->>User: Show full summary & ask explicit confirmation
  User->>Agent: "Confirm and place my order" (+ high-value approval if > ₹2,000)
  Agent->>MCP: place_order(confirmation_id, high_value_confirmed)
  MCP->>DB: Verify owner, expiry, cart_hash, guardrails & atomic UPDATE used_at
  DB-->>MCP: Order committed (PLACED)
  MCP-->>Agent: Order ORD-XXXXXX
```

## 5. Order Lifecycle

```mermaid
stateDiagram-v2
  [*] --> PLACED : place_order() with valid confirmation_id
  PLACED --> ACCEPTED : advance simulator
  PLACED --> CANCELLED : cancel_order()
  ACCEPTED --> PREPARING : advance simulator
  ACCEPTED --> CANCELLED : cancel_order()
  PREPARING --> OUT_FOR_DELIVERY : advance simulator
  OUT_FOR_DELIVERY --> DELIVERED : advance simulator
  DELIVERED --> [*]
  CANCELLED --> [*]
```

All invalid transitions (e.g. `PLACED → DELIVERED`, cancelling after `PREPARING`, or advancing a `CANCELLED` order) are rejected with `409 Conflict` / `INVALID_STATUS_TRANSITION`.

## 6. Security & Guardrail Details

- **Untrusted Data Isolation**: Restaurant `description` and dish `name` are wrapped in structured `<untrusted_data>` envelopes and flagged with `is_untrusted_text: true` before entering the LLM context.
- **Zero-Trust Tool Inputs**: `place_order`, `preview_order`, `add_to_cart`, `view_cart`, `track_order`, and `cancel_order` ignore any client/LLM-supplied `user_id`, price, fee, address override, or dietary bypass. All lookups filter by `user_id == auth_user.id`.
- **Single-Use Atomic Confirmation**: `place_order` performs a transactional conditional update (`UPDATE order_confirmations SET used_at = :now WHERE id = :id AND user_id = :uid AND used_at IS NULL AND expires_at > :now`), verifies `cart_hash` matches current cart, verifies `high_value_confirmed=True` when `total_amount > 2000`, and rechecks restaurant `is_open`, diet, and allergens before inserting `orders` + `order_items`.
- **Allergen Fail-Closed**: If `dish.allergens is None` or contains `"unknown"`, `"unspecified"`, or `"tbd"`, it cannot be treated as safe for users with declared allergens. Reasonable aliases are normalized (`peanuts` -> `peanut`, `groundnut` -> `peanut`, `milk`/`cheese`/`butter`/`paneer`/`lactose` -> `dairy`, `wheat`/`maida` -> `gluten`, `soya`/`soybean`/`tofu` -> `soy`, `nuts`/`almond`/`cashew`/`walnut` -> `tree_nut`, `eggs` -> `egg`, `prawn`/`shrimp`/`crab`/`lobster` -> `shellfish`).

## 7. ETA & Distance Policy

- Uses Haversine formula between restaurant `(lat, lng)` and user delivery `(lat, lng)`.
- When the user's delivery coordinates are not explicitly provided and address geocoding is unavailable, a **deterministic fallback** uses the city centroid derived from the dataset's restaurants in that city plus a small deterministic street-address hash offset (clamped 1.0–4.5 km), clearly labelled with `distance_source: "city_centroid_fallback"` (or `"coordinates"` when exact lat/lng are provided, `"default_fallback"` if city is unknown).
- Travel time: `max(8, round(distance_km * 3.5))` minutes (approx. ~17 km/h urban delivery speed + dispatch buffer).
- Total ETA: `max(item.prep_minutes for item in items) + travel_minutes` (or restaurant's median prep time during browsing).

## 8. Frontend Structure (`frontend/`)

React + Vite + TypeScript + Tailwind CSS with a warm, editorial food-tech design system (saffron-terracotta accent `#E85D2A`, deep charcoal ink `#18181B`, warm cream surface `#FAF7F2`, crisp card borders, Space Grotesk / Plus Jakarta Sans typography):
- `/` — Landing page
- `/auth` — Signup & Login (plus quick evaluator-demo token option)
- `/genie` — Genie AI Chat (SSE streaming, collapsible MCP tool-call trace, restaurant/dish result cards, live cart sidebar, quantity controls, totals & delivery fee, order preview card, explicit Confirm / Cancel actions, high-value > ₹2,000 double confirmation modal)
- `/profile` — User profile, city, address, diet, allergens, budget
- `/orders` — Order history
- `/orders/:id` — Live order tracking timeline with stage simulator advance & cancel controls
