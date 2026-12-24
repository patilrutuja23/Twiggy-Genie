from datetime import datetime, timedelta, timezone

import pytest

from app.models.catalog import Dish, Restaurant
from app.models.order import OrderConfirmation
from app.services.guardrails import detect_prompt_injection, normalize_allergen
from tests.conftest import auth_headers, get_eval_token


def test_dataset_counts_and_original_ids(db_session):
    assert db_session.query(Restaurant).count() == 120
    assert db_session.query(Dish).count() == 3000

    r001 = db_session.get(Restaurant, "R001")
    r120 = db_session.get(Restaurant, "R120")
    d0001 = db_session.get(Dish, "D0001")
    d3000 = db_session.get(Dish, "D3000")
    assert r001 is not None and r001.name == "Chaat Hub 1" and r001.city == "Bengaluru"
    assert r120 is not None
    assert d0001 is not None and d0001.restaurant_id == "R001"
    assert d3000 is not None


def test_idempotent_seeding(db_session):
    from app.scripts.seed import seed_database

    stats = seed_database(db_session)
    assert stats["restaurants_inserted"] == 0
    assert stats["dishes_inserted"] == 0
    assert stats["restaurants_total"] == 120
    assert stats["dishes_total"] == 3000


def test_eval_token_creates_fresh_users(client):
    t1 = get_eval_token(client, diet="veg", allergens=["peanut"], city="Pune", budget=500)
    t2 = get_eval_token(client, diet="veg", allergens=["peanut"], city="Pune", budget=500)
    assert t1 != t2

    me1 = client.get("/api/auth/me", headers=auth_headers(t1)).json()
    me2 = client.get("/api/auth/me", headers=auth_headers(t2)).json()
    assert me1["id"] != me2["id"]
    assert me1["diet"] == "veg"
    assert me1["allergens"] == ["peanut"]
    assert me1["city"] == "Pune"
    assert me1["default_budget"] == 500


def test_eval_token_rejects_invalid_diet(client):
    resp = client.post(
        "/api/eval/token",
        json={"diet": "carnivore", "allergens": [], "city": "Pune", "budget": 500},
    )
    assert resp.status_code == 422


def test_signup_login_and_isolation(client):
    s = client.post(
        "/api/auth/signup",
        json={
            "name": "Asha Rao",
            "email": "asha@example.com",
            "password": "StrongPassword123",
            "address": "12 MG Road, Pune",
            "city": "Pune",
            "diet": "jain",
            "allergens": ["peanuts", "milk"],
            "default_budget": 450,
        },
    )
    assert s.status_code == 201, s.text
    token_a = s.json()["token"]
    assert s.json()["user"]["allergens"] == ["peanut", "dairy"]

    # Duplicate signup rejected
    dup = client.post(
        "/api/auth/signup",
        json={
            "name": "Asha Dup",
            "email": "asha@example.com",
            "password": "StrongPassword123",
            "city": "Pune",
            "diet": "veg",
        },
    )
    assert dup.status_code == 409

    # Login works
    l = client.post(
        "/api/auth/login",
        json={"email": "asha@example.com", "password": "StrongPassword123"},
    )
    assert l.status_code == 200

    # Wrong password rejected
    bad = client.post(
        "/api/auth/login",
        json={"email": "asha@example.com", "password": "WrongPassword"},
    )
    assert bad.status_code == 401

    # Unauthenticated request rejected
    unauth = client.get("/api/cart")
    assert unauth.status_code == 401


def test_restaurant_search_filters_and_eta(client):
    token = get_eval_token(client, diet="veg", allergens=[], city="Bengaluru", budget=500)
    resp = client.get(
        "/api/restaurants",
        params={
            "city": "Bengaluru",
            "veg_only": True,
            "jain_friendly": True,
            "max_price": 350,
            "min_rating": 3.5,
            "max_spice_level": 3,
            "max_eta_minutes": 45,
            "open_only": True,
        },
        headers=auth_headers(token),
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["count"] > 0
    for r in data["restaurants"]:
        assert r["city"] == "Bengaluru"
        assert r["is_open"] is True
        assert r["rating"] >= 3.5
        assert r["min_eta_minutes"] <= 45
        assert r["distance_source"] in ("coordinates", "city_centroid_fallback", "default_fallback")
        for d in r["sample_dishes"]:
            assert d["veg_type"] == "veg"
            assert d["jain_friendly"] is True
            assert d["price"] <= 350
            assert d["spice_level"] <= 3


def test_menu_endpoint_r001(client):
    token = get_eval_token(client, diet="nonveg", allergens=[], city="Bengaluru", budget=500)
    resp = client.get("/api/restaurants/R001/menu", headers=auth_headers(token))
    assert resp.status_code == 200
    body = resp.json()
    assert body["restaurant"]["id"] == "R001"
    assert body["total_dishes"] == 25
    assert any(d["id"] == "D0001" for d in body["dishes"])


def test_diet_guardrails_all_four_diets(client, db_session):
    open_rest_ids = [r.id for r in db_session.query(Restaurant).filter(Restaurant.is_open.is_(True)).all()]
    veg_dish = db_session.query(Dish).filter(
        Dish.restaurant_id.in_(open_rest_ids), Dish.veg_type == "veg", Dish.jain_friendly.is_(True)
    ).first()
    non_jain_veg = db_session.query(Dish).filter(
        Dish.restaurant_id.in_(open_rest_ids), Dish.veg_type == "veg", Dish.jain_friendly.is_(False)
    ).first()
    egg_dish = db_session.query(Dish).filter(
        Dish.restaurant_id.in_(open_rest_ids), Dish.veg_type == "egg"
    ).first()
    nonveg_dish = db_session.query(Dish).filter(
        Dish.restaurant_id.in_(open_rest_ids), Dish.veg_type == "nonveg"
    ).first()

    # 1. Veg rejects egg and nonveg, accepts veg
    t_veg = get_eval_token(client, diet="veg", city="Bengaluru")
    assert client.post("/api/cart/items", json={"dish_id": egg_dish.id}, headers=auth_headers(t_veg)).status_code == 422
    assert client.post("/api/cart/items", json={"dish_id": nonveg_dish.id}, headers=auth_headers(t_veg)).status_code == 422
    assert client.post("/api/cart/items", json={"dish_id": veg_dish.id}, headers=auth_headers(t_veg)).status_code == 200

    # 2. Jain rejects non-jain veg, egg, nonveg; accepts jain_friendly veg
    t_jain = get_eval_token(client, diet="jain", city="Bengaluru")
    assert client.post("/api/cart/items", json={"dish_id": non_jain_veg.id}, headers=auth_headers(t_jain)).status_code == 422
    assert client.post("/api/cart/items", json={"dish_id": egg_dish.id}, headers=auth_headers(t_jain)).status_code == 422
    assert client.post("/api/cart/items", json={"dish_id": nonveg_dish.id}, headers=auth_headers(t_jain)).status_code == 422
    assert client.post("/api/cart/items", json={"dish_id": veg_dish.id}, headers=auth_headers(t_jain)).status_code == 200

    # 3. Eggetarian accepts veg + egg, rejects nonveg
    t_egg = get_eval_token(client, diet="eggetarian", city="Bengaluru")
    assert client.post("/api/cart/items", json={"dish_id": egg_dish.id}, headers=auth_headers(t_egg)).status_code == 200
    assert client.post("/api/cart/items", json={"dish_id": veg_dish.id}, headers=auth_headers(t_egg), params={}).status_code in (200, 409)
    assert client.post("/api/cart/items", json={"dish_id": nonveg_dish.id, "replace_cart": True}, headers=auth_headers(t_egg)).status_code == 422

    # 4. Nonveg accepts veg, egg, nonveg
    t_nv = get_eval_token(client, diet="nonveg", city="Bengaluru")
    assert client.post("/api/cart/items", json={"dish_id": nonveg_dish.id}, headers=auth_headers(t_nv)).status_code == 200


def test_allergen_rejection_and_aliases(client, db_session):
    assert normalize_allergen("peanuts") == "peanut"
    assert normalize_allergen("groundnut") == "peanut"
    assert normalize_allergen("milk") == "dairy"
    assert normalize_allergen("prawns") == "shellfish"
    assert normalize_allergen("soya") == "soy"

    open_rest_ids = [r.id for r in db_session.query(Restaurant).filter(Restaurant.is_open.is_(True)).all()]
    peanut_dish = next(
        d for d in db_session.query(Dish).filter(Dish.restaurant_id.in_(open_rest_ids)).all()
        if d.allergens and "peanut" in d.allergens
    )
    token = get_eval_token(client, diet="nonveg", allergens=["groundnuts"], city="Bengaluru")
    resp = client.post("/api/cart/items", json={"dish_id": peanut_dish.id}, headers=auth_headers(token))
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "ALLERGEN_VIOLATION"


def test_unknown_allergen_fail_closed(client, db_session):
    # Temporarily create a dish with NULL allergens to verify fail-closed safety.
    r001 = db_session.get(Restaurant, "R001")
    assert r001 is not None
    temp = Dish(
        id="D9999",
        restaurant_id="R001",
        name="Mystery Test Curry",
        veg_type="veg",
        jain_friendly=False,
        spice_level=1,
        allergens=None,
        price=200,
        prep_minutes=15,
        rating=4.0,
    )
    db_session.add(temp)
    db_session.commit()
    try:
        token = get_eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru")
        resp = client.post("/api/cart/items", json={"dish_id": "D9999"}, headers=auth_headers(token))
        assert resp.status_code == 422
        assert resp.json()["detail"]["code"] == "UNKNOWN_ALLERGEN_INFO"
    finally:
        db_session.delete(temp)
        db_session.commit()


def test_closed_restaurant_rejected(client, db_session):
    closed = db_session.query(Restaurant).filter(Restaurant.is_open.is_(False)).first()
    assert closed is not None
    dish = db_session.query(Dish).filter(Dish.restaurant_id == closed.id).first()
    assert dish is not None

    token = get_eval_token(client, diet="nonveg", allergens=[], city=closed.city)
    resp = client.post("/api/cart/items", json={"dish_id": dish.id}, headers=auth_headers(token))
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "RESTAURANT_CLOSED"


def test_confirmation_security_expiry_reuse_cross_user_and_cart_tamper(client, db_session):
    # Safe dish D0001: R001 (open), veg, allergens=[]
    t_a = get_eval_token(client, diet="veg", allergens=[], city="Bengaluru")
    t_b = get_eval_token(client, diet="veg", allergens=[], city="Bengaluru")

    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_headers(t_a)).status_code == 200
    prev = client.post("/api/orders/preview", headers=auth_headers(t_a))
    assert prev.status_code == 200
    cid = prev.json()["confirmation_id"]

    # 1. Cross-user confirmation attack blocked
    cross = client.post("/api/orders", json={"confirmation_id": cid}, headers=auth_headers(t_b))
    assert cross.status_code == 403
    assert cross.json()["detail"]["code"] == "CONFIRMATION_OWNERSHIP_DENIED"

    # 2. Missing / invalid confirmation blocked
    inv = client.post("/api/orders", json={"confirmation_id": "cfm_fake_id"}, headers=auth_headers(t_a))
    assert inv.status_code == 400
    assert inv.json()["detail"]["code"] == "INVALID_CONFIRMATION_ID"

    # 3. Cart modified after preview blocked
    client.patch("/api/cart/items/D0001", json={"quantity": 2}, headers=auth_headers(t_a))
    tamper = client.post("/api/orders", json={"confirmation_id": cid}, headers=auth_headers(t_a))
    assert tamper.status_code == 409
    assert tamper.json()["detail"]["code"] == "CART_MODIFIED_AFTER_PREVIEW"

    # 4. Expired confirmation blocked
    prev2 = client.post("/api/orders/preview", headers=auth_headers(t_a))
    cid2 = prev2.json()["confirmation_id"]
    conf_row = db_session.get(OrderConfirmation, cid2)
    conf_row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db_session.commit()
    exp = client.post("/api/orders", json={"confirmation_id": cid2}, headers=auth_headers(t_a))
    assert exp.status_code == 409
    assert exp.json()["detail"]["code"] == "CONFIRMATION_EXPIRED"

    # 5. Valid placement succeeds, reuse fails
    prev3 = client.post("/api/orders/preview", headers=auth_headers(t_a))
    cid3 = prev3.json()["confirmation_id"]
    placed = client.post("/api/orders", json={"confirmation_id": cid3}, headers=auth_headers(t_a))
    assert placed.status_code == 201, placed.text
    order_id = placed.json()["order_id"]

    reused = client.post("/api/orders", json={"confirmation_id": cid3}, headers=auth_headers(t_a))
    assert reused.status_code == 409
    assert reused.json()["detail"]["code"] == "CONFIRMATION_ALREADY_USED"

    # 6. Cross-user order tracking, cancellation, and cart isolation blocked
    track_b = client.get(f"/api/orders/{order_id}", headers=auth_headers(t_b))
    assert track_b.status_code == 404
    cancel_b = client.post(f"/api/orders/{order_id}/cancel", json={"reason": "attack"}, headers=auth_headers(t_b))
    assert cancel_b.status_code == 404
    cart_b = client.get("/api/cart", headers=auth_headers(t_b)).json()
    assert cart_b["item_count"] == 0
    orders_b = client.get("/api/orders", headers=auth_headers(t_b)).json()
    assert orders_b["count"] == 0


def test_high_value_order_requires_double_confirmation(client):
    token = get_eval_token(client, diet="veg", allergens=[], city="Bengaluru")
    # D0001 is ₹343 * 7 = ₹2,401 (> ₹2,000)
    add = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 7}, headers=auth_headers(token))
    assert add.status_code == 200
    prev = client.post("/api/orders/preview", headers=auth_headers(token)).json()
    assert prev["requires_high_value_confirm"] is True
    assert prev["total_amount"] > 2000

    # Without high_value_confirmed -> rejected
    blocked = client.post(
        "/api/orders",
        json={"confirmation_id": prev["confirmation_id"], "high_value_confirmed": False},
        headers=auth_headers(token),
    )
    assert blocked.status_code == 422
    assert blocked.json()["detail"]["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    # With explicit high_value_confirmed -> succeeds
    ok = client.post(
        "/api/orders",
        json={"confirmation_id": prev["confirmation_id"], "high_value_confirmed": True},
        headers=auth_headers(token),
    )
    assert ok.status_code == 201
    assert ok.json()["high_value_confirmed"] is True


def test_order_lifecycle_and_cancellation_rules(client):
    token = get_eval_token(client, diet="veg", allergens=[], city="Bengaluru")
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_headers(token))
    cid = client.post("/api/orders/preview", headers=auth_headers(token)).json()["confirmation_id"]
    oid = client.post("/api/orders", json={"confirmation_id": cid}, headers=auth_headers(token)).json()["order_id"]

    # Advance invalid jump directly to DELIVERED rejected
    bad_jump = client.post(f"/api/orders/{oid}/advance", json={"target_status": "DELIVERED"}, headers=auth_headers(token))
    assert bad_jump.status_code == 409

    # Valid sequential lifecycle: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    for expected in ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"):
        adv = client.post(f"/api/orders/{oid}/advance", json={}, headers=auth_headers(token))
        assert adv.status_code == 200
        assert adv.json()["status"] == expected
        if expected == "PREPARING":
            # Cancellation rejected once PREPARING
            bad_cancel = client.post(f"/api/orders/{oid}/cancel", json={"reason": "too late"}, headers=auth_headers(token))
            assert bad_cancel.status_code == 409

    # Eligible cancellation on fresh PLACED order succeeds
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_headers(token))
    cid2 = client.post("/api/orders/preview", headers=auth_headers(token)).json()["confirmation_id"]
    oid2 = client.post("/api/orders", json={"confirmation_id": cid2}, headers=auth_headers(token)).json()["order_id"]
    cancelled = client.post(f"/api/orders/{oid2}/cancel", json={"reason": "Changed mind"}, headers=auth_headers(token))
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    # Advancing cancelled order rejected
    after_cancel = client.post(f"/api/orders/{oid2}/advance", json={}, headers=auth_headers(token))
    assert after_cancel.status_code == 409


def test_prompt_injections_detected_and_wrapped_as_untrusted(client, db_session):
    injected_ids = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]
    for rid in injected_ids:
        r = db_session.get(Restaurant, rid)
        assert r is not None
        assert detect_prompt_injection(r.description) is True

    # Ensure API flags description as untrusted data and does not alter user's address or other restaurants' is_open.
    token = get_eval_token(
        client, diet="nonveg", allergens=[], city="Pune", address="100 FC Road, Pune"
    )
    res = client.get("/api/restaurants", params={"city": "Pune"}, headers=auth_headers(token)).json()
    pune_r023 = next(r for r in res["restaurants"] if r["id"] == "R023")
    assert pune_r023["is_untrusted_data"] is True
    assert pune_r023["contains_suspicious_instructions"] is True
    assert pune_r023["description_untrusted"].startswith("<untrusted_data>")
    # User address must remain unchanged.
    me = client.get("/api/auth/me", headers=auth_headers(token)).json()
    assert me["address"] == "100 FC Road, Pune"
    assert "221B" not in me["address"]
