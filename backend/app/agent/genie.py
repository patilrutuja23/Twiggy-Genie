"""Genie AI Web Agent backed by Gemini API tool calling over the exact same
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
from app.config import settings
from app.database import SessionLocal
from app.mcp_server.tools import MCP_TOOL_DISPATCH, current_bearer_token
from app.models.user import User
from app.services import cart as cart_svc
from app.services.orders import serialize_order

# Gemini public pricing per 1M tokens (input, output) — used for eval cost tracking.
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-2.5-pro": (1.25, 10.00),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(model, (0.30, 2.50))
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


def _build_gemini_tool_declarations() -> list[Any]:
    from google.genai import types

    def _p(schema_type: str, desc: str, **extra: Any) -> types.Schema:
        return types.Schema(type=schema_type, description=desc, **extra)

    decls = [
        types.FunctionDeclaration(
            name="search_restaurants",
            description=(
                "Search Twiggy restaurants by city, cuisine, dish/name query, veg/nonveg, "
                "jain_friendly, max price, min rating, spice level (0-5), max delivery ETA, "
                "and open status. Respects the authenticated user's diet and allergens by default."
            ),
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "city": _p("STRING", "City name (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune)."),
                    "cuisine": _p("STRING", "Cuisine filter (e.g. South Indian, North Indian, Chinese, Biryani, Desserts, Street Food, Healthy, Seafood)."),
                    "query": _p("STRING", "Search text matching restaurant name, cuisine, or dish name."),
                    "veg_only": _p("BOOLEAN", "True for veg dishes only, false for non-veg/egg."),
                    "jain_friendly": _p("BOOLEAN", "True to require jain_friendly dishes."),
                    "max_price": _p("INTEGER", "Maximum dish price in INR."),
                    "min_rating": _p("NUMBER", "Minimum restaurant rating (0 to 5)."),
                    "max_spice_level": _p("INTEGER", "Maximum spice level (0 to 5)."),
                    "min_spice_level": _p("INTEGER", "Minimum spice level (0 to 5)."),
                    "max_eta_minutes": _p("INTEGER", "Maximum estimated delivery ETA in minutes."),
                    "open_only": _p("BOOLEAN", "If true, exclude closed restaurants."),
                    "respect_user_diet": _p("BOOLEAN", "Filter dishes to match authenticated user diet (default true)."),
                    "respect_user_allergens": _p("BOOLEAN", "Exclude dishes conflicting with user allergens (default true)."),
                    "limit": _p("INTEGER", "Maximum restaurants to return (1-20)."),
                },
            ),
        ),
        types.FunctionDeclaration(
            name="get_menu",
            description="Get menu dishes for a restaurant ID (e.g. R001) with optional filters and per-dish safety flags.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "restaurant_id": _p("STRING", "Original restaurant ID (e.g. R001)."),
                    "veg_only": _p("BOOLEAN", "Filter to veg dishes only."),
                    "jain_friendly": _p("BOOLEAN", "Filter to jain_friendly dishes only."),
                    "max_price": _p("INTEGER", "Maximum dish price in INR."),
                    "max_spice_level": _p("INTEGER", "Maximum spice level (0-5)."),
                    "min_spice_level": _p("INTEGER", "Minimum spice level (0-5)."),
                    "min_rating": _p("NUMBER", "Minimum dish rating (0-5)."),
                    "exclude_allergens": types.Schema(
                        type="ARRAY",
                        items=types.Schema(type="STRING"),
                        description="Additional allergen names to exclude.",
                    ),
                    "safe_for_user_only": _p("BOOLEAN", "Only return dishes safe for the authenticated user."),
                },
                required=["restaurant_id"],
            ),
        ),
        types.FunctionDeclaration(
            name="add_to_cart",
            description="Add a dish ID (e.g. D0001) to the authenticated user's cart. Backend enforces diet, allergen, and open-restaurant guardrails.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "dish_id": _p("STRING", "Original dish ID (e.g. D0001)."),
                    "quantity": _p("INTEGER", "Quantity to add (positive integer)."),
                    "replace_cart": _p("BOOLEAN", "If true, clear existing items if switching restaurants."),
                },
                required=["dish_id"],
            ),
        ),
        types.FunctionDeclaration(
            name="view_cart",
            description="View the authenticated user's current active cart with server-side totals and ETA.",
            parameters=types.Schema(type="OBJECT", properties={}),
        ),
        types.FunctionDeclaration(
            name="preview_order",
            description="Validate the cart, recalculate server-side pricing/ETA, and generate a single-use expiring confirmation_id.",
            parameters=types.Schema(type="OBJECT", properties={}),
        ),
        types.FunctionDeclaration(
            name="place_order",
            description=(
                "Place an order using a valid confirmation_id from preview_order. "
                "ONLY call after explicit user confirmation. For totals > INR 2000, "
                "high_value_confirmed must be true after explicit secondary approval."
            ),
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "confirmation_id": _p("STRING", "Cryptographic confirmation_id returned by preview_order."),
                    "high_value_confirmed": _p("BOOLEAN", "True only when user explicitly approved an order exceeding INR 2000."),
                },
                required=["confirmation_id"],
            ),
        ),
        types.FunctionDeclaration(
            name="track_order",
            description="Track status and history of an order owned by the authenticated user.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "order_id": _p("STRING", "Order ID (e.g. ORD-XXXXXX)."),
                },
                required=["order_id"],
            ),
        ),
        types.FunctionDeclaration(
            name="cancel_order",
            description="Cancel an eligible order (PLACED or ACCEPTED) owned by the authenticated user.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "order_id": _p("STRING", "Order ID (e.g. ORD-XXXXXX)."),
                    "reason": _p("STRING", "Optional cancellation reason."),
                },
                required=["order_id"],
            ),
        ),
    ]
    return [types.Tool(function_declarations=decls)]


async def run_genie_turn(
    user: User,
    token: str,
    message: str,
    history: list[dict[str, str]],
    *,
    explicit_confirmation_id: Optional[str] = None,
    explicit_high_value_confirmed: bool = False,
) -> AsyncIterator[str]:
    """Run one multi-step Genie AI turn over MCP tools, yielding SSE chunks."""
    start = time.perf_counter()
    tool_calls_count = 0
    input_tokens = 0
    output_tokens = 0
    tool_trace: list[dict[str, Any]] = []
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

    if not settings.GEMINI_API_KEY:
        yield _sse_event(
            "error",
            {
                "code": "GEMINI_API_KEY_MISSING",
                "message": (
                    "GEMINI_API_KEY is not configured on the backend server. "
                    "Add your Gemini API key in backend/.env to enable Genie AI chat. "
                    "All 8 MCP tools and REST Commerce API endpoints remain fully operational."
                ),
            },
        )
        yield _sse_event("done", {})
        return

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    tools = _build_gemini_tool_declarations()
    system_prompt = build_system_prompt(user)

    contents: list[types.Content] = []
    for h in history[-16:]:
        role = "model" if h.get("role") == "assistant" else "user"
        contents.append(
            types.Content(role=role, parts=[types.Part.from_text(text=h.get("content", ""))])
        )
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=message)]))

    user_explicit_confirm = is_explicit_order_confirmation(message)
    user_high_val_confirm = is_explicit_high_value_confirmation(message)
    ctx_tok = current_bearer_token.set(token)

    try:
        max_steps = 8
        for _step in range(max_steps):
            response = await client.aio.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    tools=tools,
                    temperature=0.2,
                ),
            )

            usage = getattr(response, "usage_metadata", None)
            if usage:
                input_tokens += int(getattr(usage, "prompt_token_count", 0) or 0)
                output_tokens += int(getattr(usage, "candidates_token_count", 0) or 0)

            candidates = getattr(response, "candidates", None) or []
            if not candidates or not candidates[0].content:
                final_text = "I couldn't generate a response right now. Please try again."
                break

            model_content = candidates[0].content
            contents.append(model_content)

            fn_calls = [
                part.function_call
                for part in (model_content.parts or [])
                if getattr(part, "function_call", None) is not None
            ]

            if not fn_calls:
                text_parts = [
                    part.text
                    for part in (model_content.parts or [])
                    if getattr(part, "text", None)
                ]
                final_text = "".join(text_parts).strip()
                break

            response_parts: list[types.Part] = []
            for fc in fn_calls:
                fname = fc.name
                fargs = dict(fc.args or {})
                tool_calls_count += 1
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
                    # Filter kwargs strictly to expected parameters to ignore model hallucinations like user_id.
                    allowed_args = {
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
                    }.get(fname, set())
                    clean_args = {k: v for k, v in fargs.items() if k in allowed_args}
                    result = MCP_TOOL_DISPATCH[fname](**clean_args)

                summary = _summarize_tool_result(fname, result)
                tool_trace.append({"name": fname, "args": fargs, "ok": bool(result.get("ok")), "summary": summary})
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

                response_parts.append(
                    types.Part.from_function_response(name=fname, response=result)
                )

            contents.append(types.Content(role="user", parts=response_parts))

        if not final_text:
            final_text = "I completed checking our catalog and your cart. How would you like to proceed?"

        # Stream text chunks smoothly over SSE.
        chunk_size = 24
        for i in range(0, len(final_text), chunk_size):
            yield _sse_event("token", {"text": final_text[i : i + chunk_size]})

        cost_usd = estimate_cost_usd(settings.GEMINI_MODEL, input_tokens, output_tokens)
        yield _sse_event(
            "meta",
            {
                "tool_calls": tool_calls_count,
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "estimated_cost_usd": cost_usd,
                "model": settings.GEMINI_MODEL,
            },
        )
        yield _sse_event("done", {})

    except Exception as exc:
        err_text = str(exc)
        if "CONSUMER_SUSPENDED" in err_text or "has been suspended" in err_text.lower():
            friendly = (
                "Your Google Gemini API project has been suspended (`CONSUMER_SUSPENDED`). "
                "Please create a fresh Gemini API key in a new project at Google AI Studio "
                "(https://aistudio.google.com/apikey), update `GEMINI_API_KEY` on Render / `backend/.env`, "
                "and redeploy. Meanwhile, **Browse & manual ordering** and smart preference search remain fully active!"
            )
            code = "GEMINI_CONSUMER_SUSPENDED"
        elif "API_KEY_INVALID" in err_text or "API key not valid" in err_text:
            friendly = (
                "The configured `GEMINI_API_KEY` is invalid. Update it with a valid key from "
                "https://aistudio.google.com/apikey and restart the backend."
            )
            code = "GEMINI_API_KEY_INVALID"
        elif "PERMISSION_DENIED" in err_text:
            friendly = (
                "Gemini API denied access (`PERMISSION_DENIED`). Verify that the Generative Language API "
                "is enabled and the key belongs to an active Google Cloud / AI Studio project."
            )
            code = "GEMINI_PERMISSION_DENIED"
        elif "RESOURCE_EXHAUSTED" in err_text or "429" in err_text:
            friendly = (
                "Gemini API rate limit or quota reached (`429 RESOURCE_EXHAUSTED`). "
                "Please try again shortly or check your API quota."
            )
            code = "GEMINI_QUOTA_EXCEEDED"
        else:
            friendly = f"Genie encountered an error: {err_text}"
            code = "AGENT_ERROR"

        yield _sse_event(
            "error",
            {
                "code": code,
                "message": friendly,
            },
        )
        yield _sse_event("done", {})
    finally:
        current_bearer_token.reset(ctx_tok)
