import json
import types as pytypes

import pytest

from app.agent.genie import _build_groq_tool_declarations, estimate_cost_usd
from app.agent.prompts import (
    is_explicit_high_value_confirmation,
    is_explicit_order_confirmation,
)
from app.config import settings
from app.models.order import Order
from tests.conftest import auth_headers, get_eval_token


def _parse_sse_events(body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in body.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        ev_name = "message"
        data_raw = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_name = line[6:].strip()
            elif line.startswith("data:"):
                data_raw += line[5:].strip()
        if data_raw:
            events.append((ev_name, json.loads(data_raw)))
    return events


def test_groq_tool_declarations_match_exact_eight_tools():
    tools = _build_groq_tool_declarations()
    assert len(tools) == 8
    names = {t["function"]["name"] for t in tools}
    assert names == {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
    for t in tools:
        assert t["type"] == "function"
        assert "parameters" in t["function"]


def test_groq_cost_estimation():
    assert settings.GROQ_MODEL == "openai/gpt-oss-120b"
    assert estimate_cost_usd("openai/gpt-oss-120b", 1_000_000, 1_000_000) == 1.04


def test_groq_model_env_override_and_blank_fallback(monkeypatch):
    from app.config import DEFAULT_GROQ_MODEL, Settings

    monkeypatch.setenv("GROQ_MODEL", "custom/override-model")
    assert Settings().GROQ_MODEL == "custom/override-model"

    monkeypatch.setenv("GROQ_MODEL", "   ")
    assert Settings().GROQ_MODEL == DEFAULT_GROQ_MODEL


@pytest.mark.parametrize(
    "msg",
    ["", "ok", "okay", "sure", "sounds good", "looks good", "maybe", "hmm", "nice", "go ahead?", "place my order?"],
)
def test_ambiguous_messages_never_confirm_order(msg):
    assert is_explicit_order_confirmation(msg) is False


@pytest.mark.parametrize(
    "msg",
    [
        "Confirm and place my order",
        "Yes, please place my order",
        "Place the order now",
        "I explicitly confirm this order",
    ],
)
def test_explicit_order_confirmation_phrases(msg):
    assert is_explicit_order_confirmation(msg) is True


def test_high_value_confirmation_phrases():
    assert is_explicit_high_value_confirmation("Confirm order") is False
    assert is_explicit_high_value_confirmation("Yes, I confirm the order over 2000") is True
    assert is_explicit_high_value_confirmation("Confirm high-value order") is True


def test_chat_stream_requires_auth(client):
    resp = client.post("/api/chat/stream", json={"message": "hi"})
    assert resp.status_code == 401


def test_chat_stream_reports_missing_groq_key_honestly(client, monkeypatch):
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    token = get_eval_token(client, diet="veg", allergens=[], city="Bengaluru")
    resp = client.post(
        "/api/chat/stream",
        json={"message": "find veg food"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse_events(resp.text)
    ev_names = [e[0] for e in events]
    assert "error" in ev_names
    assert events[0][1]["code"] == "GROQ_API_KEY_MISSING"
    assert ev_names[-1] == "done"


def test_chat_stream_explicit_confirm_places_order_via_mcp(client):
    token = get_eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_headers(token)).status_code == 200
    prev = client.post("/api/orders/preview", headers=auth_headers(token)).json()
    cid = prev["confirmation_id"]

    resp = client.post(
        "/api/chat/stream",
        json={"message": "Confirm and place my order", "confirmation_id": cid},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    by_name = {}
    for k, v in events:
        by_name.setdefault(k, []).append(v)

    assert by_name["tool_call"][0]["name"] == "place_order"
    assert by_name["tool_result"][0]["ok"] is True
    assert by_name["order"][0]["order"]["status"] == "PLACED"
    assert by_name["cart"][0]["cart"]["item_count"] == 0
    assert events[-1][0] == "done"

    resp2 = client.post(
        "/api/chat/stream",
        json={"message": "Confirm again", "confirmation_id": cid},
        headers=auth_headers(token),
    )
    events2 = _parse_sse_events(resp2.text)
    tool_res2 = next(v for k, v in events2 if k == "tool_result")
    assert tool_res2["ok"] is False
    assert tool_res2["error"]["code"] == "CONFIRMATION_ALREADY_USED"


def test_genie_agent_blocks_unconfirmed_place_order_and_streams_mcp_trace(client, db_session, monkeypatch):
    """Test full multi-turn Groq tool-calling loop with a fake AsyncGroq stub.

    Verifies:
    - Real MCP tools run end-to-end (search_restaurants -> add_to_cart -> preview_order)
    - Spoofed model kwargs (user_id, price) are stripped
    - Model attempting place_order on ambiguous message ("sounds good") is BLOCKED
    - Visible SSE trace events (tool_call, tool_result, cards, cart, preview, token, meta, done) stream cleanly
    """
    import groq

    class _FakeFn:
        def __init__(self, name, arguments):
            self.name = name
            self.arguments = json.dumps(arguments)

    class _FakeToolCall:
        def __init__(self, tc_id, name, arguments):
            self.id = tc_id
            self.type = "function"
            self.function = _FakeFn(name, arguments)

    class _FakeMessage:
        def __init__(self, content=None, tool_calls=None):
            self.content = content
            self.tool_calls = tool_calls or []

    class _FakeChoice:
        def __init__(self, message):
            self.message = message

    class _FakeUsage:
        prompt_tokens = 120
        completion_tokens = 45

    class _FakeResponse:
        def __init__(self, message):
            self.choices = [_FakeChoice(message)]
            self.usage = _FakeUsage()

    step_counter = {"n": 0}

    class _FakeCompletions:
        async def create(self, **kwargs):
            assert kwargs["model"] == settings.GROQ_MODEL
            assert len(kwargs["tools"]) == 8
            step_counter["n"] += 1
            if step_counter["n"] == 1:
                return _FakeResponse(
                    _FakeMessage(
                        tool_calls=[
                            _FakeToolCall(
                                "call_1",
                                "search_restaurants",
                                {"city": "Bengaluru", "veg_only": True, "open_only": True},
                            )
                        ]
                    )
                )
            if step_counter["n"] == 2:
                return _FakeResponse(
                    _FakeMessage(
                        tool_calls=[
                            _FakeToolCall(
                                "call_2",
                                "add_to_cart",
                                {"dish_id": "D0001", "quantity": 1, "user_id": "spoofed_admin", "price": 1},
                            )
                        ]
                    )
                )
            if step_counter["n"] == 3:
                return _FakeResponse(
                    _FakeMessage(
                        tool_calls=[
                            _FakeToolCall("call_3", "preview_order", {}),
                            _FakeToolCall("call_4", "place_order", {"confirmation_id": "cfm_should_be_blocked"}),
                        ]
                    )
                )
            return _FakeResponse(
                _FakeMessage(
                    content="I prepared your preview for **Mysore Masala Dosa** (₹395). Please explicitly confirm to place it."
                )
            )

    class _FakeAsyncGroq:
        def __init__(self, api_key):
            assert api_key == "gsk_fake_test_key"
            self.chat = pytypes.SimpleNamespace(completions=_FakeCompletions())

    monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_fake_test_key")
    monkeypatch.setattr(groq, "AsyncGroq", _FakeAsyncGroq)

    token = get_eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    me = client.get("/api/auth/me", headers=auth_headers(token)).json()
    before_orders = db_session.query(Order).filter(Order.user_id == me["id"]).count()

    resp = client.post(
        "/api/chat/stream",
        json={"message": "sounds good", "history": []},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    ev_names = [e[0] for e in events]

    assert "tool_call" in ev_names
    assert "tool_result" in ev_names
    assert "cards" in ev_names
    assert "cart" in ev_names
    assert "preview" in ev_names
    assert "token" in ev_names
    assert "meta" in ev_names
    assert ev_names[-1] == "done"

    cart_ev = next(v for k, v in events if k == "cart")
    assert cart_ev["cart"]["total_amount"] == 395
    assert cart_ev["cart"]["user_id"] == me["id"]

    place_res = next(v for k, v in events if k == "tool_result" and v["name"] == "place_order")
    assert place_res["ok"] is False
    assert place_res["error"]["code"] == "EXPLICIT_CONFIRMATION_REQUIRED"

    meta_ev = next(v for k, v in events if k == "meta")
    assert meta_ev["model"] == "openai/gpt-oss-120b"
    assert meta_ev["tool_calls"] == 4

    after_orders = db_session.query(Order).filter(Order.user_id == me["id"]).count()
    assert after_orders == before_orders == 0


def test_smart_nlp_search_endpoint_parses_preferences_and_enforces_safety(client):
    token = get_eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    resp = client.get(
        "/api/restaurants/smart-search",
        params={"q": "spicy veg under 350 no dairy"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    f = body["parsed_filters"]
    assert f["veg_only"] is True
    assert f["max_price"] == 350
    assert f["min_spice_level"] == 3
    assert "dairy" in f["exclude_allergens"]
    assert len(body["extracted_tags"]) >= 3
    for r in body["restaurants"]:
        for d in r["sample_dishes"]:
            assert d["veg_type"] == "veg"
            assert d["price"] <= 350
            assert d["spice_level"] >= 3
            assert "dairy" not in (d["allergens"] or [])
            assert "peanut" not in (d["allergens"] or [])


@pytest.mark.parametrize(
    "exc_cls_name,exc_msg,expected_code",
    [
        ("AuthenticationError", "Invalid API Key", "GROQ_API_KEY_INVALID"),
        ("RateLimitError", "Rate limit exceeded (429)", "GROQ_RATE_LIMIT"),
        ("NotFoundError", "model_decommissioned: does not exist", "GROQ_MODEL_UNAVAILABLE"),
        ("PermissionDeniedError", "403 permission_denied", "GROQ_PERMISSION_DENIED"),
        ("APIConnectionError", "Connection error", "GROQ_CONNECTION_ERROR"),
    ],
)
def test_genie_agent_maps_groq_errors_to_friendly_messages(
    client, monkeypatch, exc_cls_name, exc_msg, expected_code
):
    import groq

    FakeExc = type(exc_cls_name, (RuntimeError,), {})

    class _BrokenCompletions:
        async def create(self, **_kwargs):
            raise FakeExc(exc_msg)

    class _BrokenAsyncGroq:
        def __init__(self, api_key):
            self.chat = pytypes.SimpleNamespace(completions=_BrokenCompletions())

    monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_test")
    monkeypatch.setattr(groq, "AsyncGroq", _BrokenAsyncGroq)

    token = get_eval_token(client, diet="veg", allergens=[], city="Bengaluru")
    resp = client.post(
        "/api/chat/stream",
        json={"message": "find food", "history": []},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    err_ev = next(v for k, v in events if k == "error")
    assert err_ev["code"] == expected_code
    assert events[-1][0] == "done"
