"""Cart service enforcing ownership, single-restaurant consistency,
and deterministic safety guardrails before any item enters the cart.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models.cart import Cart, CartItem
from app.models.catalog import Dish, Restaurant
from app.models.user import User
from app.services.geo import estimate_distance, estimate_eta_minutes
from app.services.guardrails import (
    GuardrailViolationError,
    has_unknown_allergens,
    validate_dish_for_user,
    validate_restaurant_open,
)


def get_or_create_active_cart(db: Session, user: User) -> Cart:
    cart = (
        db.query(Cart)
        .filter(Cart.user_id == user.id, Cart.status == "active")
        .order_by(Cart.created_at.desc())
        .first()
    )
    if cart is None:
        cart = Cart(
            user_id=user.id,
            delivery_address=user.address or f"{user.city}, India",
            delivery_lat=user.lat,
            delivery_lng=user.lng,
            status="active",
        )
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def compute_cart_pricing(
    db: Session, cart: Cart, user: User
) -> dict[str, Any]:
    items = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id)
        .order_by(CartItem.created_at.asc())
        .all()
    )

    if not items:
        return {
            "cart_id": cart.id,
            "user_id": user.id,
            "restaurant": None,
            "delivery_address": cart.delivery_address or user.address or f"{user.city}, India",
            "items": [],
            "item_count": 0,
            "subtotal": 0,
            "delivery_fee": 0,
            "taxes": 0,
            "total_amount": 0,
            "eta_minutes": None,
            "distance_km": None,
            "distance_source": None,
            "requires_high_value_confirm": False,
        }

    # Always recalculate prices from canonical Dish records server-side.
    rest: Optional[Restaurant] = (
        db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    )
    serialized_items: list[dict[str, Any]] = []
    subtotal = 0
    max_prep = 0
    total_qty = 0

    for ci in items:
        dish = db.get(Dish, ci.dish_id)
        if not dish:
            continue
        if rest is None:
            rest = db.get(Restaurant, dish.restaurant_id)
        unit_price = int(dish.price)
        line_total = unit_price * int(ci.quantity)
        subtotal += line_total
        total_qty += int(ci.quantity)
        max_prep = max(max_prep, int(dish.prep_minutes))
        serialized_items.append(
            {
                "id": ci.id,
                "dish_id": dish.id,
                "name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": list(dish.allergens) if dish.allergens is not None else None,
                "allergens_unknown": has_unknown_allergens(dish),
                "prep_minutes": dish.prep_minutes,
                "unit_price": unit_price,
                "quantity": int(ci.quantity),
                "line_total": line_total,
            }
        )

    delivery_fee = int(settings.DELIVERY_FEE_FLAT) if subtotal > 0 else 0
    taxes = int(round(subtotal * settings.TAX_RATE))
    total_amount = subtotal + delivery_fee + taxes

    eta_minutes = None
    distance_km = None
    distance_source = None
    rest_info = None
    if rest is not None:
        dist = estimate_distance(
            restaurant_lat=rest.lat,
            restaurant_lng=rest.lng,
            user_lat=cart.delivery_lat if cart.delivery_lat is not None else user.lat,
            user_lng=cart.delivery_lng if cart.delivery_lng is not None else user.lng,
            user_city=user.city,
            user_address=cart.delivery_address or user.address,
            restaurant_city=rest.city,
            db=db,
        )
        eta_minutes = estimate_eta_minutes(max_prep, dist)
        distance_km = dist.distance_km
        distance_source = dist.distance_source
        rest_info = {
            "id": rest.id,
            "name": rest.name,
            "city": rest.city,
            "cuisine": rest.cuisine,
            "rating": rest.rating,
            "is_open": rest.is_open,
            "open_hours": rest.open_hours,
        }

    return {
        "cart_id": cart.id,
        "user_id": user.id,
        "restaurant": rest_info,
        "delivery_address": cart.delivery_address or user.address or f"{user.city}, India",
        "items": serialized_items,
        "item_count": total_qty,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "taxes": taxes,
        "total_amount": total_amount,
        "eta_minutes": eta_minutes,
        "distance_km": distance_km,
        "distance_source": distance_source,
        "requires_high_value_confirm": total_amount > settings.HIGH_VALUE_THRESHOLD,
    }


def compute_cart_hash(cart_view: dict[str, Any]) -> str:
    canonical = {
        "cart_id": cart_view["cart_id"],
        "restaurant_id": cart_view["restaurant"]["id"] if cart_view.get("restaurant") else None,
        "delivery_address": cart_view["delivery_address"],
        "items": sorted(
            [
                {
                    "dish_id": i["dish_id"],
                    "quantity": i["quantity"],
                    "unit_price": i["unit_price"],
                }
                for i in cart_view["items"]
            ],
            key=lambda x: x["dish_id"],
        ),
        "subtotal": cart_view["subtotal"],
        "delivery_fee": cart_view["delivery_fee"],
        "taxes": cart_view["taxes"],
        "total_amount": cart_view["total_amount"],
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def view_cart(db: Session, user: User) -> dict[str, Any]:
    cart = get_or_create_active_cart(db, user)
    return compute_cart_pricing(db, cart, user)


def add_item_to_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    *,
    replace_cart_if_different_restaurant: bool = False,
) -> dict[str, Any]:
    if quantity <= 0:
        raise GuardrailViolationError(
            code="INVALID_QUANTITY",
            message="Quantity must be a positive integer.",
        )

    dish = db.query(Dish).filter(Dish.id == dish_id.strip().upper()).first()
    if not dish:
        raise GuardrailViolationError(
            code="DISH_NOT_FOUND",
            message=f"Dish '{dish_id}' was not found.",
        )

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if not restaurant:
        raise GuardrailViolationError(
            code="RESTAURANT_NOT_FOUND",
            message=f"Restaurant '{dish.restaurant_id}' for dish '{dish.id}' was not found.",
        )

    # Enforce closed-restaurant, diet, and allergen guardrails BEFORE item enters cart.
    validate_restaurant_open(restaurant)
    validate_dish_for_user(dish, user, restaurant)

    cart = get_or_create_active_cart(db, user)
    if cart.restaurant_id and cart.restaurant_id != restaurant.id and cart.items:
        if replace_cart_if_different_restaurant:
            db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()
            cart.restaurant_id = restaurant.id
        else:
            existing_rest = db.get(Restaurant, cart.restaurant_id)
            raise GuardrailViolationError(
                code="RESTAURANT_MISMATCH",
                message=(
                    f"Your cart currently contains items from "
                    f"'{existing_rest.name if existing_rest else cart.restaurant_id}'. "
                    "Clear your cart or pass replace_cart=true to switch restaurants."
                ),
                details={
                    "current_restaurant_id": cart.restaurant_id,
                    "requested_restaurant_id": restaurant.id,
                },
            )
    else:
        cart.restaurant_id = restaurant.id

    existing_item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id)
        .first()
    )
    if existing_item:
        existing_item.quantity += int(quantity)
        existing_item.unit_price_snapshot = int(dish.price)
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=int(quantity),
                unit_price_snapshot=int(dish.price),
            )
        )

    db.commit()
    db.refresh(cart)
    return compute_cart_pricing(db, cart, user)


def update_cart_item_quantity(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int,
) -> dict[str, Any]:
    cart = get_or_create_active_cart(db, user)
    item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id.strip().upper())
        .first()
    )
    if not item:
        raise GuardrailViolationError(
            code="CART_ITEM_NOT_FOUND",
            message=f"Dish '{dish_id}' is not in your cart.",
        )

    if quantity <= 0:
        db.delete(item)
        db.flush()
        remaining = db.query(CartItem).filter(CartItem.cart_id == cart.id).count()
        if remaining == 0:
            cart.restaurant_id = None
    else:
        dish = db.get(Dish, item.dish_id)
        if dish:
            rest = db.get(Restaurant, dish.restaurant_id)
            validate_dish_for_user(dish, user, rest)
            item.unit_price_snapshot = int(dish.price)
        item.quantity = int(quantity)

    db.commit()
    db.refresh(cart)
    return compute_cart_pricing(db, cart, user)


def remove_item_from_cart(db: Session, user: User, dish_id: str) -> dict[str, Any]:
    return update_cart_item_quantity(db, user, dish_id, quantity=0)


def clear_cart(db: Session, user: User) -> dict[str, Any]:
    cart = get_or_create_active_cart(db, user)
    db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()
    cart.restaurant_id = None
    db.commit()
    db.refresh(cart)
    return compute_cart_pricing(db, cart, user)


def update_cart_delivery_address(
    db: Session,
    user: User,
    delivery_address: str,
    delivery_lat: Optional[float] = None,
    delivery_lng: Optional[float] = None,
) -> dict[str, Any]:
    cart = get_or_create_active_cart(db, user)
    cart.delivery_address = delivery_address.strip()
    if delivery_lat is not None and delivery_lng is not None:
        cart.delivery_lat = delivery_lat
        cart.delivery_lng = delivery_lng
    db.commit()
    db.refresh(cart)
    return compute_cart_pricing(db, cart, user)
