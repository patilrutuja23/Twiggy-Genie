import json
import sys
import types as pytypes

import pytest

from app.agent.genie import _build_gemini_tool_declarations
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


def test_gemini_tool_declarations_match_exact_eight_tools():
    tools = _build_gemini_tool_declarations()
    assert len(tools) == 1
    names = {fd.name for fd in tools[0].function_declarations}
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


def test_chat_stream_reports_missing_gemini_key_honestly(client, monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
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
    assert events[0][1]["code"] == "GEMINI_API_KEY_MISSING"
    assert ev_names[-1] == "done"


def test_chat_stream_explicit_confirm_places_order_via_mcp(client):
    token = get_eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    # Build cart & preview through real Commerce API / MCP service layer.
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_headers(token)).status_code == 200
    prev = client.post("/api/orders/preview", headers=auth_headers(token)).json()
    cid = prev["confirmation_id"]

    # Confirm via /api/chat/stream -> invokes real MCP tool_place_order.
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

    # Reusing same confirmation via /api/chat/stream must fail.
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
    """Test full multi-turn Gemini tool-calling loop with a fake SDK client stub.

    Verifies:
    - Real MCP tools run end-to-end (search_restaurants -> add_to_cart -> preview_order)
    - Spoofed model kwargs (user_id, price) are stripped
    - Model attempting place_order on ambiguous message ("sounds good") is BLOCKED
    - Visible SSE trace events (tool_call, tool_result, cards, cart, preview, token, meta, done) stream cleanly
    """
    from google import genai
    from google.genai import types as gtypes

    class _FakeFunctionCall:
        def __init__(self, name, args):
            self.name = name
            self.args = args

    class _FakePart:
        def __init__(self, *, text=None, function_call=None):
            self.text = text
            self.function_call = function_call

    class _FakeContent:
        def __init__(self, parts, role="model"):
            self.parts = parts
            self.role = role

    class _FakeCandidate:
        def __init__(self, content):
            self.content = content

    class _FakeUsage:
        prompt_token_count = 120
        candidates_token_count = 45

    class _FakeResponse:
        def __init__(self, parts):
            self.candidates = [_FakeCandidate(_FakeContent(parts))]
            self.usage_metadata = _FakeUsage()

    step_counter = {"n": 0}

    class _FakeModels:
        async def generate_content(self, **_kwargs):
            step_counter["n"] += 1
            if step_counter["n"] == 1:
                return _FakeResponse(
                    [
                        _FakePart(
                            function_call=_FakeFunctionCall(
                                "search_restaurants",
                                {"city": "Bengaluru", "veg_only": True, "open_only": True},
                            )
                        )
                    ]
                )
            if step_counter["n"] == 2:
                return _FakeResponse(
                    [
                        _FakePart(
                            function_call=_FakeFunctionCall(
                                "add_to_cart",
                                {"dish_id": "D0001", "quantity": 1, "user_id": "spoofed_admin", "price": 1},
                            )
                        )
                    ]
                )
            if step_counter["n"] == 3:
                return _FakeResponse(
                    [
                        _FakePart(function_call=_FakeFunctionCall("preview_order", {})),
                        _FakePart(
                            function_call=_FakeFunctionCall(
                                "place_order", {"confirmation_id": "cfm_should_be_blocked"}
                            )
                        ),
                    ]
                )
            return _FakeResponse(
                [_FakePart(text="I prepared your preview for **Mysore Masala Dosa** (₹395). Please explicitly confirm to place it.")]
            )

    class _FakeClient:
        def __init__(self, api_key):
            assert api_key == "fake-test-key"
            self.aio = pytypes.SimpleNamespace(models=_FakeModels())

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setattr(genai, "Client", _FakeClient)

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

    # Spoofed price=1 must be ignored; real canonical dish total is Rs.395.
    cart_ev = next(v for k, v in events if k == "cart")
    assert cart_ev["cart"]["total_amount"] == 395
    assert cart_ev["cart"]["user_id"] == me["id"]

    # Unconfirmed place_order MUST be blocked at the agent safety gate.
    place_res = next(v for k, v in events if k == "tool_result" and v["name"] == "place_order")
    assert place_res["ok"] is False
    assert place_res["error"]["code"] == "EXPLICIT_CONFIRMATION_REQUIRED"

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


def test_genie_agent_maps_consumer_suspended_error_to_friendly_message(client, monkeypatch):
    from google import genai

    class _BrokenModels:
        async def generate_content(self, **_kwargs):
            raise RuntimeError(
                "403 PERMISSION_DENIED. {'error': {'code': 403, 'message': \"Permission denied: Consumer 'projects/971771764985' has been suspended.\"}}"
            )

    class _BrokenClient:
        def __init__(self, api_key):
            self.aio = pytypes.SimpleNamespace(models=_BrokenModels())

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "suspended-key")
    monkeypatch.setattr(genai, "Client", _BrokenClient)

    token = get_eval_token(client, diet="veg", allergens=[], city="Bengaluru")
    resp = client.post(
        "/api/chat/stream",
        json={"message": "find food", "history": []},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    err_ev = next(v for k, v in events if k == "error")
    assert err_ev["code"] == "GEMINI_CONSUMER_SUSPENDED"
    assert "aistudio.google.com/apikey" in err_ev["message"]
    assert "Browse & manual ordering" in err_ev["message"]
