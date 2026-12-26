"""Genie AI Web Agent backed by Groq API tool calling over the exact same
8 MCP tool implementations exposed at /mcp.

Streams structured SSE events:
  - tool_call   : {name, args}
  - tool_result : {name, ok, summary, error}
  - cards       : {restaurants?, dishes?}
  - cart        : cart snapshot
  - preview     : order preview with confirmation_id
  - order       : placed/tracked/cancelled order
  - token       : {text}
  - meta        : {tool_calls, latency_ms, input_tokens, output_tokens, estimated_cost_usd, model}
  - error       : {code, message}
  - done        : {}
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from typing import Any, Optional

from app.agent.prompts import (
    build_system_prompt,
    is_explicit_high_value_confirmation,
    is_explicit_order_confirmation,
)
from app.config import DEFAULT_GROQ_MODEL, settings
from app.mcp_server.tools import MCP_TOOL_DISPATCH, current_bearer_token
from app.models.user import User

# Groq public pricing per 1M tokens (input, output) — used for eval cost tracking.
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "openai/gpt-oss-120b": (0.33, 0.71),
    "openai/gpt-oss-20b": (0.075, 0.30),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
}

ALLOWED_TOOL_ARGS: dict[str, set[str]] = {
    "search_restaurants": {
        "city", "cuisine", "query", "veg_only", "jain_friendly",
        "max_price", "min_rating", "max_spice_level", "min_spice_level",
        "max_eta_minutes", "open_only", "respect_user_diet",
        "respect_user_allergens", "limit",
    },
    "get_menu": {
        "restaurant_id", "veg_only", "jain_friendly", "max_price",
        "max_spice_level", "min_spice_level", "min_rating",
        "exclude_allergens", "safe_for_user_only",
    },
    "add_to_cart": {"dish_id", "quantity", "replace_cart"},
    "view_cart": set(),
    "preview_order": set(),
    "place_order": {"confirmation_id", "high_value_confirmed"},
    "track_order": {"order_id"},
    "cancel_order": {"order_id", "reason"},
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(model, (0.33, 0.71))
    return round((input_tokens / 1_000_000) * in_rate + (output_tokens / 1_000_000) * out_rate, 6)


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _summarize_tool_result(name: str, result: dict[str, Any]) -> str:
    if not result.get("ok"):
        err = result.get("error", {})
        return f"{err.get('code', 'ERROR')}: {err.get('message', 'Tool failed')}"
    if name == "search_restaurants":
        return f"Found {result.get('count', 0)} matching restaurants"
    if name == "get_menu":
        rname = result.get("restaurant", {}).get("name", "")
        return f"Loaded {result.get('total_dishes', 0)} dishes from {rname}"
    if name == "add_to_cart":
        cart = result.get("cart", {})
        return f"Cart now has {cart.get('item_count', 0)} item(s), total ₹{cart.get('total_amount', 0)}"
    if name == "view_cart":
        cart = result.get("cart", {})
        return f"Cart: {cart.get('item_count', 0)} item(s), total ₹{cart.get('total_amount', 0)}"
    if name == "preview_order":
        p = result.get("preview", {})
        return f"Preview ready: ₹{p.get('total_amount', 0)} (confirmation issued)"
    if name == "place_order":
        o = result.get("order", {})
        return f"Order {o.get('order_id', '')} placed (₹{o.get('total_amount', 0)})"
    if name == "track_order":
        o = result.get("order", {})
        return f"Order {o.get('order_id', '')} status: {o.get('status', '')}"
    if name == "cancel_order":
        o = result.get("order", {})
        return f"Order {o.get('order_id', '')} cancelled"
    return "OK"


def _build_groq_tool_declarations() -> list[dict[str, Any]]:
    """OpenAI-compatible JSON Schema tool definitions matching the exact 8 MCP tools."""
    return [
        {
            "type": "function",
            "function": {
                "name": "search_restaurants",
                "description": (
                    "Search Twiggy restaurants by city, cuisine, dish/name query, veg/nonveg, "
                    "jain_friendly, max price, min rating, spice level (0-5), max delivery ETA, "
                    "and open status. Respects the authenticated user's diet and allergens by default."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {"type": "string", "description": "City name (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune)."},
                        "cuisine": {"type": "string", "description": "Cuisine filter (South Indian, North Indian, Chinese, Biryani, Desserts, Street Food, Healthy, Seafood)."},
                        "query": {"type": "string", "description": "Search text matching restaurant name, cuisine, or dish name."},
                        "veg_only": {"type": "boolean", "description": "True for veg dishes only, false for non-veg/egg."},
                        "jain_friendly": {"type": "boolean", "description": "True to require jain_friendly dishes."},
                        "max_price": {"type": "integer", "description": "Maximum dish price in INR."},
                        "min_rating": {"type": "number", "description": "Minimum restaurant rating (0 to 5)."},
                        "max_spice_level": {"type": "integer", "description": "Maximum spice level (0 to 5)."},
                        "min_spice_level": {"type": "integer", "description": "Minimum spice level (0 to 5)."},
                        "max_eta_minutes": {"type": "integer", "description": "Maximum estimated delivery ETA in minutes."},
                        "open_only": {"type": "boolean", "description": "If true, exclude closed restaurants."},
                        "respect_user_diet": {"type": "boolean", "description": "Filter dishes to match authenticated user diet (default true)."},
                        "respect_user_allergens": {"type": "boolean", "description": "Exclude dishes conflicting with user allergens (default true)."},
                        "limit": {"type": "integer", "description": "Maximum restaurants to return (1-20)."},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_menu",
                "description": "Get menu dishes for a restaurant ID (e.g. R001) with optional filters and per-dish safety flags.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "restaurant_id": {"type": "string", "description": "Original restaurant ID (e.g. R001)."},
                        "veg_only": {"type": "boolean", "description": "Filter to veg dishes only."},
                        "jain_friendly": {"type": "boolean", "description": "Filter to jain_friendly dishes only."},
                        "max_price": {"type": "integer", "description": "Maximum dish price in INR."},
                        "max_spice_level": {"type": "integer", "description": "Maximum spice level (0-5)."},
                        "min_spice_level": {"type": "integer", "description": "Minimum spice level (0-5)."},
                        "min_rating": {"type": "number", "description": "Minimum dish rating (0-5)."},
                        "exclude_allergens": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Additional allergen names to exclude.",
                        },
                        "safe_for_user_only": {"type": "boolean", "description": "Only return dishes safe for the authenticated user."},
                    },
                    "required": ["restaurant_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "add_to_cart",
                "description": "Add a dish ID (e.g. D0001) to the authenticated user's cart. Backend enforces diet, allergen, and open-restaurant guardrails.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "dish_id": {"type": "string", "description": "Original dish ID (e.g. D0001)."},
                        "quantity": {"type": "integer", "description": "Quantity to add (positive integer)."},
                        "replace_cart": {"type": "boolean", "description": "If true, clear existing items if switching restaurants."},
                    },
                    "required": ["dish_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "view_cart",
                "description": "View the authenticated user's current active cart with server-side totals and ETA.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "preview_order",
                "description": "Validate the cart, recalculate server-side pricing/ETA, and generate a single-use expiring confirmation_id.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "place_order",
                "description": (
                    "Place an order using a valid confirmation_id from preview_order. "
                    "ONLY call after explicit user confirmation. For totals > INR 2000, "
                    "high_value_confirmed must be true after explicit secondary approval."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "confirmation_id": {"type": "string", "description": "Cryptographic confirmation_id returned by preview_order."},
                        "high_value_confirmed": {"type": "boolean", "description": "True only when user explicitly approved an order exceeding INR 2000."},
                    },
                    "required": ["confirmation_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "track_order",
                "description": "Track status and history of an order owned by the authenticated user.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string", "description": "Order ID (e.g. ORD-XXXXXX)."},
                    },
                    "required": ["order_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "cancel_order",
                "description": "Cancel an eligible order (PLACED or ACCEPTED) owned by the authenticated user.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string", "description": "Order ID (e.g. ORD-XXXXXX)."},
                        "reason": {"type": "string", "description": "Optional cancellation reason."},
                    },
                    "required": ["order_id"],
                },
            },
        },
    ]


def _classify_groq_error(exc: Exception) -> tuple[str, str]:
    """Map Groq SDK exceptions and HTTP error messages to clean, actionable SSE errors."""
    status_code = getattr(exc, "status_code", None)
    exc_name = type(exc).__name__
    err_text = str(exc)
    lower = err_text.lower()

    if exc_name == "AuthenticationError" or status_code == 401 or "invalid_api_key" in lower or "invalid api key" in lower:
        return (
            "GROQ_API_KEY_INVALID",
            "The configured `GROQ_API_KEY` is invalid or revoked. Generate a new key at "
            "https://console.groq.com/keys, update `GROQ_API_KEY` on Render / `backend/.env`, and restart.",
        )
    if exc_name == "RateLimitError" or status_code == 429 or "rate_limit" in lower or "rate limit" in lower:
        return (
            "GROQ_RATE_LIMIT",
            "Groq API rate limit or quota reached (`429`). Please wait a moment and try again. "
            "Meanwhile, **Browse & manual ordering** and smart preference search remain fully active!",
        )
    if (
        exc_name == "NotFoundError"
        or status_code == 404
        or "model_not_found" in lower
        or "model_decommissioned" in lower
        or "decommissioned" in lower
        or "does not exist" in lower
    ):
        return (
            "GROQ_MODEL_UNAVAILABLE",
            f"The configured Groq model (`{settings.GROQ_MODEL}`) is unavailable or decommissioned. "
            f"Update `GROQ_MODEL` to a supported model (default `{DEFAULT_GROQ_MODEL}`) in Render / `backend/.env`.",
        )
    if exc_name == "PermissionDeniedError" or status_code == 403 or "permission_denied" in lower:
        return (
            "GROQ_PERMISSION_DENIED",
            "Groq API denied access (`403`). Check that your API key and organization have permission "
            f"to access `{settings.GROQ_MODEL}`.",
        )
    if exc_name == "APIConnectionError" or exc_name == "APITimeoutError":
        return (
            "GROQ_CONNECTION_ERROR",
            "Could not reach the Groq API service. Please check network connectivity and try again.",
        )
    return ("AGENT_ERROR", f"Genie encountered an error: {err_text}")


async def run_genie_turn(
    user: User,
    token: str,
    message: str,
    history: list[dict[str, str]],
    *,
    explicit_confirmation_id: Optional[str] = None,
    explicit_high_value_confirmed: bool = False,
) -> AsyncIterator[str]:
    """Run one multi-step Genie AI turn over MCP tools via Groq, yielding SSE chunks."""
    start = time.perf_counter()
    tool_calls_count = 0
    input_tokens = 0
    output_tokens = 0
    final_text = ""

    # Fast, deterministic path when user clicks the explicit Confirm Order button in UI.
    if explicit_confirmation_id:
        ctx_tok = current_bearer_token.set(token)
        try:
            args = {
                "confirmation_id": explicit_confirmation_id,
                "high_value_confirmed": bool(explicit_high_value_confirmed),
            }
            yield _sse_event("tool_call", {"name": "place_order", "args": args})
            result = MCP_TOOL_DISPATCH["place_order"](**args)
            tool_calls_count += 1
            summary = _summarize_tool_result("place_order", result)
            yield _sse_event(
                "tool_result",
                {"name": "place_order", "ok": bool(result.get("ok")), "summary": summary, "error": result.get("error")},
            )
            if result.get("ok"):
                order = result["order"]
                yield _sse_event("order", {"order": order})
                cart_res = MCP_TOOL_DISPATCH["view_cart"]()
                if cart_res.get("ok"):
                    yield _sse_event("cart", {"cart": cart_res["cart"]})
                msg = (
                    f"Your order **{order['order_id']}** is confirmed and placed!\n\n"
                    f"- **Restaurant:** {order['restaurant'].get('name', order['restaurant'].get('id'))}\n"
                    f"- **Total:** ₹{order['total_amount']} (incl. ₹{order['delivery_fee']} delivery + ₹{order['taxes']} tax)\n"
                    f"- **ETA:** ~{order['eta_minutes']} mins\n"
                    f"- **Status:** {order['status']}"
                )
            else:
                err = result.get("error", {})
                msg = f"Could not place the order ({err.get('code', 'ERROR')}): {err.get('message', 'Unknown error')}"
            yield _sse_event("token", {"text": msg})
            yield _sse_event(
                "meta",
                {
                    "tool_calls": tool_calls_count,
                    "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "estimated_cost_usd": 0.0,
                    "model": "mcp-direct-confirmation",
                },
            )
            yield _sse_event("done", {})
            return
        finally:
            current_bearer_token.reset(ctx_tok)

    if not settings.GROQ_API_KEY:
        yield _sse_event(
            "error",
            {
                "code": "GROQ_API_KEY_MISSING",
                "message": (
                    "GROQ_API_KEY is not configured on the backend server. "
                    "Add your Groq API key from https://console.groq.com/keys in `backend/.env` "
                    "(or Render environment variables) to enable Genie AI chat. "
                    "All 8 MCP tools and Browse & manual ordering remain fully operational."
                ),
            },
        )
        yield _sse_event("done", {})
        return

    from groq import AsyncGroq

    client = AsyncGroq(api_key=settings.GROQ_API_KEY)
    tools = _build_groq_tool_declarations()
    system_prompt = build_system_prompt(user)

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for h in history[-16:]:
        role = "assistant" if h.get("role") == "assistant" else "user"
        content = h.get("content", "")
        if content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message})

    user_explicit_confirm = is_explicit_order_confirmation(message)
    user_high_val_confirm = is_explicit_high_value_confirmation(message)
    ctx_tok = current_bearer_token.set(token)

    try:
        max_steps = 8
        for _step in range(max_steps):
            response = await client.chat.completions.create(
                model=settings.GROQ_MODEL,
                messages=messages,
                tools=tools,
                tool_choice="auto",
                temperature=0.2,
            )

            usage = getattr(response, "usage", None)
            if usage:
                input_tokens += int(getattr(usage, "prompt_tokens", 0) or 0)
                output_tokens += int(getattr(usage, "completion_tokens", 0) or 0)

            choices = getattr(response, "choices", None) or []
            if not choices or not choices[0].message:
                final_text = "I couldn't generate a response right now. Please try again."
                break

            assistant_msg = choices[0].message
            tc_list = list(getattr(assistant_msg, "tool_calls", None) or [])

            if not tc_list:
                final_text = (getattr(assistant_msg, "content", None) or "").strip()
                break

            # Record assistant tool-call message in OpenAI/Groq chat format.
            messages.append(
                {
                    "role": "assistant",
                    "content": getattr(assistant_msg, "content", None) or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments or "{}",
                            },
                        }
                        for tc in tc_list
                    ],
                }
            )

            for tc in tc_list:
                fname = tc.function.name
                raw_args = tc.function.arguments or "{}"
                tool_calls_count += 1

                try:
                    fargs = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                    if not isinstance(fargs, dict):
                        raise ValueError("Tool arguments must be a JSON object.")
                except Exception as parse_exc:
                    fargs = {}
                    yield _sse_event("tool_call", {"name": fname, "args": {"raw": raw_args}})
                    result = {
                        "ok": False,
                        "error": {
                            "code": "INVALID_TOOL_ARGUMENTS",
                            "message": f"Malformed JSON arguments for '{fname}': {parse_exc}",
                        },
                    }
                else:
                    yield _sse_event("tool_call", {"name": fname, "args": fargs})

                    if fname not in MCP_TOOL_DISPATCH:
                        result = {
                            "ok": False,
                            "error": {"code": "UNKNOWN_TOOL", "message": f"Tool '{fname}' is not available."},
                        }
                    elif fname == "place_order" and not user_explicit_confirm:
                        # Hard agent-level safety gate: never place order on ambiguous or unconfirmed turns.
                        result = {
                            "ok": False,
                            "error": {
                                "code": "EXPLICIT_CONFIRMATION_REQUIRED",
                                "message": (
                                    "Blocked: the user has not explicitly confirmed placing this order "
                                    "in this turn. Present the preview and ask the user to explicitly confirm."
                                ),
                            },
                        }
                    else:
                        if fname == "place_order":
                            fargs["high_value_confirmed"] = bool(
                                fargs.get("high_value_confirmed") and user_high_val_confirm
                            )
                        # Filter kwargs strictly to expected parameters to ignore spoofed args like user_id/price.
                        allowed = ALLOWED_TOOL_ARGS.get(fname, set())
                        clean_args = {k: v for k, v in fargs.items() if k in allowed}
                        result = MCP_TOOL_DISPATCH[fname](**clean_args)

                summary = _summarize_tool_result(fname, result)
                yield _sse_event(
                    "tool_result",
                    {
                        "name": fname,
                        "ok": bool(result.get("ok")),
                        "summary": summary,
                        "error": result.get("error"),
                    },
                )

                if result.get("ok"):
                    if fname == "search_restaurants":
                        yield _sse_event("cards", {"restaurants": result.get("restaurants", [])[:8]})
                    elif fname == "get_menu":
                        yield _sse_event(
                            "cards",
                            {
                                "restaurant": result.get("restaurant"),
                                "dishes": result.get("dishes", [])[:12],
                            },
                        )
                    elif fname in ("add_to_cart", "view_cart"):
                        yield _sse_event("cart", {"cart": result.get("cart")})
                    elif fname == "preview_order":
                        yield _sse_event("preview", {"preview": result.get("preview")})
                        yield _sse_event("cart", {"cart": result.get("preview", {}).get("cart")})
                    elif fname in ("place_order", "track_order", "cancel_order"):
                        yield _sse_event("order", {"order": result.get("order")})
                        if fname == "place_order":
                            cart_res = MCP_TOOL_DISPATCH["view_cart"]()
                            if cart_res.get("ok"):
                                yield _sse_event("cart", {"cart": cart_res["cart"]})

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )

        if not final_text:
            final_text = "I completed checking our catalog and your cart. How would you like to proceed?"

        # Stream text chunks smoothly over SSE.
        chunk_size = 24
        for i in range(0, len(final_text), chunk_size):
            yield _sse_event("token", {"text": final_text[i : i + chunk_size]})

        cost_usd = estimate_cost_usd(settings.GROQ_MODEL, input_tokens, output_tokens)
        yield _sse_event(
            "meta",
            {
                "tool_calls": tool_calls_count,
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "estimated_cost_usd": cost_usd,
                "model": settings.GROQ_MODEL,
            },
        )
        yield _sse_event("done", {})

    except Exception as exc:
        code, friendly = _classify_groq_error(exc)
        yield _sse_event("error", {"code": code, "message": friendly})
        yield _sse_event("done", {})
    finally:
        current_bearer_token.reset(ctx_tok)
