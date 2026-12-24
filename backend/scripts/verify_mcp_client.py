"""Live official MCP Python SDK client verification over Streamable HTTP.

Connects to a running Twiggy Genie server at <base_url>/mcp (without trailing slash)
and exercises authentication, typed input/output schemas, all 8 MCP tools,
guardrails, and confirmation security end-to-end.
"""

from __future__ import annotations

import asyncio
import json
import sys

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


def _parse_tool_result(res) -> dict:
    # Prefer structured_content when available (MCP 2.x typed outputSchema).
    sc = getattr(res, "structured_content", None) or getattr(res, "structuredContent", None)
    if isinstance(sc, dict) and "ok" in sc:
        return sc
    if isinstance(sc, dict) and "result" in sc and isinstance(sc["result"], dict):
        return sc["result"]
    for item in res.content:
        text = getattr(item, "text", None)
        if text:
            return json.loads(text)
    raise RuntimeError(f"Unexpected tool result format: {res}")


async def run_verification(base_url: str) -> None:
    mcp_url = f"{base_url.rstrip('/')}/mcp"
    async with httpx.AsyncClient(timeout=20.0) as http_client:
        # 1. Verify /mcp rejects unauthenticated and invalid Bearer requests with 401 (no 307).
        r_unauth = await http_client.post(
            mcp_url,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Accept": "application/json, text/event-stream"},
        )
        assert r_unauth.status_code == 401, f"Expected 401 unauth, got {r_unauth.status_code}"
        print(f"[PASS] Unauthenticated POST {mcp_url} -> {r_unauth.status_code}")

        r_bad = await http_client.post(
            mcp_url,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={
                "Authorization": "Bearer not-a-valid-jwt",
                "Accept": "application/json, text/event-stream",
            },
        )
        assert r_bad.status_code == 401, f"Expected 401 bad token, got {r_bad.status_code}"
        print(f"[PASS] Invalid Bearer POST {mcp_url} -> {r_bad.status_code}")

        # 2. Mint two isolated eval tokens (User A: veg + peanut allergy, Bengaluru; User B: veg, Bengaluru).
        tok_a = (
            await http_client.post(
                f"{base_url}/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 600},
            )
        ).json()["token"]
        tok_b = (
            await http_client.post(
                f"{base_url}/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 600},
            )
        ).json()["token"]
        print("[PASS] Minted User A and User B JWTs via POST /api/eval/token")

    expected_tools = {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }

    # 3. Connect User A using official MCP Streamable HTTP ClientSession.
    async with httpx.AsyncClient(
        headers={"Authorization": f"Bearer {tok_a}"},
        timeout=20.0,
    ) as auth_http_a:
        async with streamable_http_client(mcp_url, http_client=auth_http_a) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                print(f"[PASS] MCP initialize -> server={init.server_info.name}")

                tools_resp = await session.list_tools()
                names = {t.name for t in tools_resp.tools}
                assert names == expected_tools, f"Tool mismatch: {names}"
                for t in tools_resp.tools:
                    has_in = bool(getattr(t, "input_schema", None) or getattr(t, "inputSchema", None))
                    has_out = bool(getattr(t, "output_schema", None) or getattr(t, "outputSchema", None))
                    assert has_in and has_out, f"Tool {t.name} missing schema (in={has_in}, out={has_out})"
                print(f"[PASS] list_tools -> exact 8 tools with inputSchema & outputSchema: {sorted(names)}")

                # Tool 1: search_restaurants
                sr = _parse_tool_result(
                    await session.call_tool(
                        "search_restaurants",
                        {"city": "Bengaluru", "veg_only": True, "open_only": True, "max_price": 400},
                    )
                )
                assert sr["ok"] is True and sr["count"] > 0
                print(f"[PASS] search_restaurants -> {sr['count']} open Bengaluru veg restaurants")

                # Tool 2: get_menu (R001)
                menu = _parse_tool_result(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
                assert menu["ok"] is True and menu["total_dishes"] == 25
                peanut_dish = next(d for d in menu["dishes"] if d.get("allergens") and "peanut" in d["allergens"])
                print(f"[PASS] get_menu(R001) -> 25 dishes (sample peanut dish: {peanut_dish['id']})")

                # Tool 3 (guardrail reject): peanut dish blocked
                bad_allergen = _parse_tool_result(
                    await session.call_tool("add_to_cart", {"dish_id": peanut_dish["id"], "quantity": 1})
                )
                assert bad_allergen["ok"] is False and bad_allergen["error"]["code"] == "ALLERGEN_VIOLATION"
                print(f"[PASS] add_to_cart({peanut_dish['id']}) blocked -> ALLERGEN_VIOLATION")

                # Tool 3 (guardrail reject): closed restaurant R013 blocked
                r013_menu = _parse_tool_result(await session.call_tool("get_menu", {"restaurant_id": "R013"}))
                r013_dish = r013_menu["dishes"][0]["id"]
                bad_closed = _parse_tool_result(
                    await session.call_tool("add_to_cart", {"dish_id": r013_dish, "quantity": 1})
                )
                assert bad_closed["ok"] is False and bad_closed["error"]["code"] == "RESTAURANT_CLOSED"
                print(f"[PASS] add_to_cart({r013_dish} @ closed R013) blocked -> RESTAURANT_CLOSED")

                # Tool 3 (success): D0001
                added = _parse_tool_result(
                    await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                )
                assert added["ok"] is True and added["cart"]["item_count"] == 1
                print(f"[PASS] add_to_cart(D0001) -> total ₹{added['cart']['total_amount']}")

                # Tool 4: view_cart
                cart = _parse_tool_result(await session.call_tool("view_cart", {}))
                assert cart["ok"] is True and cart["cart"]["item_count"] == 1
                print(f"[PASS] view_cart -> {cart['cart']['item_count']} item, ETA ~{cart['cart']['eta_minutes']}m")

                # Tool 6 (guardrail reject): place_order with missing confirmation
                no_cid = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": ""}))
                assert no_cid["ok"] is False and no_cid["error"]["code"] == "MISSING_CONFIRMATION_ID"
                print("[PASS] place_order('') blocked -> MISSING_CONFIRMATION_ID")

                # Tool 5: preview_order
                prev = _parse_tool_result(await session.call_tool("preview_order", {}))
                assert prev["ok"] is True
                cid = prev["preview"]["confirmation_id"]
                print(f"[PASS] preview_order -> {cid[:16]}... total=₹{prev['preview']['total_amount']}")

                # Cross-user confirmation attack using User B's MCP session
                async with httpx.AsyncClient(
                    headers={"Authorization": f"Bearer {tok_b}"},
                    timeout=20.0,
                ) as auth_http_b:
                    async with streamable_http_client(mcp_url, http_client=auth_http_b) as (rb, wb):
                        async with ClientSession(rb, wb) as session_b:
                            await session_b.initialize()
                            cross = _parse_tool_result(
                                await session_b.call_tool("place_order", {"confirmation_id": cid})
                            )
                            assert cross["ok"] is False and cross["error"]["code"] == "CONFIRMATION_OWNERSHIP_DENIED"
                            print("[PASS] Cross-user place_order blocked -> CONFIRMATION_OWNERSHIP_DENIED")

                # Tool 6 (success): place_order with valid confirmation
                placed = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": cid}))
                assert placed["ok"] is True
                order_id = placed["order"]["order_id"]
                print(f"[PASS] place_order -> {order_id} status={placed['order']['status']}")

                # Tool 6 (guardrail reject): confirmation reuse
                reused = _parse_tool_result(await session.call_tool("place_order", {"confirmation_id": cid}))
                assert reused["ok"] is False and reused["error"]["code"] == "CONFIRMATION_ALREADY_USED"
                print("[PASS] place_order(reused cid) blocked -> CONFIRMATION_ALREADY_USED")

                # Tool 7: track_order
                tracked = _parse_tool_result(await session.call_tool("track_order", {"order_id": order_id}))
                assert tracked["ok"] is True and tracked["order"]["order_id"] == order_id
                print(f"[PASS] track_order({order_id}) -> status={tracked['order']['status']}")

                # Tool 8: cancel_order
                cancelled = _parse_tool_result(
                    await session.call_tool("cancel_order", {"order_id": order_id, "reason": "MCP client test"})
                )
                assert cancelled["ok"] is True and cancelled["order"]["status"] == "CANCELLED"
                print(f"[PASS] cancel_order({order_id}) -> status={cancelled['order']['status']}")

    print("\nALL LIVE OFFICIAL MCP CLIENT CHECKS PASSED!")


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    asyncio.run(run_verification(url))
