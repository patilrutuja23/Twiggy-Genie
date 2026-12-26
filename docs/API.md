# Twiggy Genie — API & MCP Reference

## Authentication & Evaluator Endpoint

### `POST /api/eval/token`
Creates a brand-new isolated user on every call and returns a valid JWT usable as the `Authorization: Bearer <token>` credential for both REST endpoints and `/mcp`.

**Request body:**
```json
{
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Pune",
  "budget": 500
}
```
Allowed `diet` values: `veg`, `jain`, `eggetarian`, `nonveg`.

**Response (`200 OK`):**
```json
{
  "token": "eyJhbGciOiJIUzI1NiIs..."
}
```

### Standard Auth
- `POST /api/auth/signup` — Create account (returns `{ token, user }`)
- `POST /api/auth/login` — Sign in (returns `{ token, user }`)
- `GET /api/auth/me` — Fetch authenticated user profile
- `PUT /api/auth/me` — Update address, city, diet, allergens, budget

## Commerce API (All require `Authorization: Bearer <token>`)

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/restaurants` | Search restaurants (`city`, `cuisine`, `query`, `veg_only`, `jain_friendly`, `max_price`, `min_rating`, `max_spice_level`, `min_spice_level`, `max_eta_minutes`, `open_only`, `respect_user_diet`, `respect_user_allergens`, `limit`) |
| `GET` | `/api/restaurants/{id}/menu` | Menu for restaurant (e.g. `R001`), per-dish ETA & safety flags |
| `GET` | `/api/cart` | View active cart with server-side subtotal, ₹35 delivery fee, 5% tax, total, ETA |
| `POST` | `/api/cart/items` | Add `{ dish_id, quantity, replace_cart }` (enforces closed restaurant, diet, allergen, unknown-allergen rules) |
| `PATCH` | `/api/cart/items/{dish_id}` | Update `{ quantity }` (`0` removes item) |
| `DELETE` | `/api/cart/items/{dish_id}` | Remove single dish |
| `DELETE` | `/api/cart` | Clear cart |
| `PUT` | `/api/cart/address` | Update `{ delivery_address, delivery_lat?, delivery_lng? }` |
| `POST` | `/api/orders/preview` | Validate cart, recalculate pricing/ETA, issue cryptographic single-use `confirmation_id` |
| `POST` | `/api/orders` | Place order with `{ confirmation_id, high_value_confirmed? }` (requires `high_value_confirmed: true` above ₹2,000) |
| `GET` | `/api/orders` | List authenticated user's orders |
| `GET` | `/api/orders/{order_id}` | Track single order owned by authenticated user |
| `POST` | `/api/orders/{order_id}/cancel` | Cancel eligible (`PLACED` or `ACCEPTED`) order |
| `POST` | `/api/orders/{order_id}/advance` | Lifecycle simulator: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` |
| `POST` | `/api/chat/stream` | SSE streaming Genie AI agent backed by Groq (`llama-3.3-70b-versatile`) + the 8 MCP tools |

## Authenticated MCP Server (`/mcp`)

- **Transport:** Streamable HTTP (`stateless_http=True`, `json_response=True`)
- **Auth:** `Authorization: Bearer <jwt>` required on every request (`401` if missing/invalid)
- **Exact 8 tools:**
  1. `search_restaurants`
  2. `get_menu`
  3. `add_to_cart`
  4. `view_cart`
  5. `preview_order`
  6. `place_order`
  7. `track_order`
  8. `cancel_order`

## System Endpoints
- `GET /health` — Health probe (`{"status": "ok", "service": "Twiggy Genie API", "mcp_endpoint": "/mcp"}`)
- `GET /docs` — Interactive OpenAPI Swagger UI
