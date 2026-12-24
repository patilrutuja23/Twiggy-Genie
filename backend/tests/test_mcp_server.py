from app.mcp_server.server import mcp
from app.mcp_server.tools import (
    current_bearer_token,
    tool_add_to_cart,
    tool_cancel_order,
    tool_get_menu,
    tool_place_order,
    tool_preview_order,
    tool_search_restaurants,
    tool_track_order,
    tool_view_cart,
)
from tests.conftest import get_eval_token

EXPECTED_MCP_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


import asyncio


def test_mcp_exposes_exact_eight_tools():
    tools = asyncio.run(mcp.list_tools())
    registered = {t.name for t in tools}
    assert registered == EXPECTED_MCP_TOOLS
    for t in tools:
        assert getattr(t, "input_schema", None) or getattr(t, "inputSchema", None)
        assert getattr(t, "output_schema", None) or getattr(t, "outputSchema", None)


def test_mcp_endpoint_rejects_unauthenticated_requests(client):
    resp = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"Accept": "application/json, text/event-stream"},
        follow_redirects=False,
    )
    assert resp.status_code == 401


def test_all_eight_mcp_tools_end_to_end(client):
    token = get_eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=600)
    tok_ctx = current_bearer_token.set(token)
    try:
        # 1. search_restaurants
        sr = tool_search_restaurants(city="Bengaluru", veg_only=True, open_only=True, max_price=400)
        assert sr["ok"] is True and sr["count"] > 0

        # 2. get_menu on R001
        menu = tool_get_menu(restaurant_id="R001")
        assert menu["ok"] is True and menu["restaurant"]["id"] == "R001"
        assert menu["total_dishes"] == 25

        # 3. add_to_cart with D0001 (veg, no peanut, open R001)
        added = tool_add_to_cart(dish_id="D0001", quantity=1)
        assert added["ok"] is True and added["cart"]["item_count"] == 1

        # 4. view_cart
        cart = tool_view_cart()
        assert cart["ok"] is True and cart["cart"]["total_amount"] == added["cart"]["total_amount"]

        # 5. preview_order
        prev = tool_preview_order()
        assert prev["ok"] is True
        cid = prev["preview"]["confirmation_id"]
        assert cid.startswith("cfm_")

        # 6. place_order
        placed = tool_place_order(confirmation_id=cid)
        assert placed["ok"] is True
        oid = placed["order"]["order_id"]
        assert placed["order"]["status"] == "PLACED"

        # 7. track_order
        tracked = tool_track_order(order_id=oid)
        assert tracked["ok"] is True and tracked["order"]["order_id"] == oid

        # 8. cancel_order
        cancelled = tool_cancel_order(order_id=oid, reason="MCP test cancellation")
        assert cancelled["ok"] is True and cancelled["order"]["status"] == "CANCELLED"
    finally:
        current_bearer_token.reset(tok_ctx)


def test_mcp_streamable_http_tools_list_and_call(client):
    token = get_eval_token(client, diet="veg", allergens=[], city="Bengaluru", budget=500)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    init_resp = client.post(
        "/mcp/",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest-mcp-client", "version": "1.0.0"},
            },
        },
    )
    assert init_resp.status_code == 200, init_resp.text

    list_resp = client.post(
        "/mcp/",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    )
    assert list_resp.status_code == 200, list_resp.text
    tool_names = {t["name"] for t in list_resp.json()["result"]["tools"]}
    assert tool_names == EXPECTED_MCP_TOOLS

    call_resp = client.post(
        "/mcp/",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_menu", "arguments": {"restaurant_id": "R001"}},
        },
    )
    assert call_resp.status_code == 200, call_resp.text
    assert "D0001" in str(call_resp.json())
