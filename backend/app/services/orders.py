"""Order preview, secure confirmation, atomic placement, tracking,
cancellation, and order lifecycle simulator.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import settings
from app.models.cart import Cart, CartItem
from app.models.catalog import Dish, Restaurant
from app.models.order import (
    Order,
    OrderConfirmation,
    OrderItem,
    generate_confirmation_id,
    generate_order_id,
)
from app.models.user import User
from app.services.cart import compute_cart_hash, compute_cart_pricing, get_or_create_active_cart
from app.services.guardrails import (
    GuardrailViolationError,
    requires_high_value_confirmation,
    validate_dish_for_user,
    validate_restaurant_open,
)

LIFECYCLE_ORDER = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]

VALID_TRANSITIONS: dict[str, list[str]] = {
    "PLACED": ["ACCEPTED", "CANCELLED"],
    "ACCEPTED": ["PREPARING", "CANCELLED"],
    "PREPARING": ["OUT_FOR_DELIVERY"],
    "OUT_FOR_DELIVERY": ["DELIVERED"],
    "DELIVERED": [],
    "CANCELLED": [],
}

CANCELLABLE_STATUSES = frozenset({"PLACED", "ACCEPTED"})


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _revalidate_cart_safety(db: Session, cart: Cart, user: User) -> Restaurant:
    if not cart.items:
        raise GuardrailViolationError(
            code="EMPTY_CART",
            message="Your cart is empty. Add at least one dish before previewing or placing an order.",
        )

    rest_id = cart.restaurant_id
    if not rest_id:
        first_dish = db.get(Dish, cart.items[0].dish_id)
        rest_id = first_dish.restaurant_id if first_dish else None
    restaurant = db.get(Restaurant, rest_id) if rest_id else None
    if not restaurant:
        raise GuardrailViolationError(
            code="RESTAURANT_NOT_FOUND",
            message="Restaurant associated with your cart could not be found.",
        )

    validate_restaurant_open(restaurant)

    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        if not dish:
            raise GuardrailViolationError(
                code="DISH_NOT_FOUND",
                message=f"Dish '{ci.dish_id}' in your cart no longer exists.",
            )
        if dish.restaurant_id != restaurant.id:
            raise GuardrailViolationError(
                code="RESTAURANT_MISMATCH",
                message="Cart contains dishes from multiple restaurants.",
            )
        validate_dish_for_user(dish, user, restaurant)

    return restaurant


def preview_order(db: Session, user: User) -> dict[str, Any]:
    cart = get_or_create_active_cart(db, user)
    _revalidate_cart_safety(db, cart, user)

    cart_view = compute_cart_pricing(db, cart, user)
    cart_hash = compute_cart_hash(cart_view)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=settings.CONFIRMATION_TTL_SECONDS)
    high_val = requires_high_value_confirmation(cart_view["total_amount"])

    confirmation = OrderConfirmation(
        id=generate_confirmation_id(),
        user_id=user.id,
        cart_id=cart.id,
        cart_snapshot=cart_view,
        cart_hash=cart_hash,
        subtotal=cart_view["subtotal"],
        delivery_fee=cart_view["delivery_fee"],
        taxes=cart_view["taxes"],
        total_amount=cart_view["total_amount"],
        eta_minutes=int(cart_view["eta_minutes"] or 25),
        distance_km=float(cart_view["distance_km"] or 0.0),
        distance_source=str(cart_view["distance_source"] or "default_fallback"),
        requires_high_value_confirm=high_val,
        expires_at=expires_at,
        used_at=None,
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    message = (
        f"Order total is ₹{confirmation.total_amount}, which exceeds ₹{settings.HIGH_VALUE_THRESHOLD}. "
        "Please explicitly confirm BOTH the preview AND high-value order approval before placement."
        if high_val
        else "Review the order summary below and explicitly confirm to place your order."
    )

    return {
        "confirmation_id": confirmation.id,
        "expires_at": _ensure_utc(confirmation.expires_at).isoformat(),
        "ttl_seconds": settings.CONFIRMATION_TTL_SECONDS,
        "requires_high_value_confirm": high_val,
        "high_value_threshold": settings.HIGH_VALUE_THRESHOLD,
        "cart": cart_view,
        "subtotal": confirmation.subtotal,
        "delivery_fee": confirmation.delivery_fee,
        "taxes": confirmation.taxes,
        "total_amount": confirmation.total_amount,
        "eta_minutes": confirmation.eta_minutes,
        "distance_km": confirmation.distance_km,
        "distance_source": confirmation.distance_source,
        "message": message,
    }


def serialize_order(order: Order, restaurant: Optional[Restaurant] = None) -> dict[str, Any]:
    rest = restaurant or order.restaurant
    return {
        "order_id": order.id,
        "user_id": order.user_id,
        "confirmation_id": order.confirmation_id,
        "status": order.status,
        "restaurant": {
            "id": rest.id,
            "name": rest.name,
            "city": rest.city,
            "cuisine": rest.cuisine,
            "rating": rest.rating,
        }
        if rest
        else {"id": order.restaurant_id},
        "delivery_address": order.delivery_address,
        "delivery_city": order.delivery_city,
        "items": [
            {
                "dish_id": oi.dish_id,
                "name": oi.dish_name_snapshot,
                "veg_type": oi.veg_type_snapshot,
                "allergens": oi.allergens_snapshot,
                "unit_price": oi.unit_price,
                "quantity": oi.quantity,
                "line_total": oi.line_total,
            }
            for oi in order.items
        ],
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "taxes": order.taxes,
        "total_amount": order.total_amount,
        "eta_minutes": order.eta_minutes,
        "distance_km": order.distance_km,
        "distance_source": order.distance_source,
        "high_value_confirmed": order.high_value_confirmed,
        "can_cancel": order.status in CANCELLABLE_STATUSES,
        "next_status": (
            LIFECYCLE_ORDER[LIFECYCLE_ORDER.index(order.status) + 1]
            if order.status in LIFECYCLE_ORDER[:-1]
            else None
        ),
        "status_history": order.status_history or [],
        "cancelled_reason": order.cancelled_reason,
        "created_at": _ensure_utc(order.created_at).isoformat(),
        "updated_at": _ensure_utc(order.updated_at).isoformat(),
    }


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    *,
    high_value_confirmed: bool = False,
) -> dict[str, Any]:
    cid = (confirmation_id or "").strip()
    if not cid:
        raise GuardrailViolationError(
            code="MISSING_CONFIRMATION_ID",
            message="A valid confirmation_id from preview_order is required to place an order.",
        )

    confirmation = db.query(OrderConfirmation).filter(OrderConfirmation.id == cid).first()
    if not confirmation:
        raise GuardrailViolationError(
            code="INVALID_CONFIRMATION_ID",
            message="The provided confirmation_id is invalid or does not exist.",
        )

    # Strict ownership check: never leak another user's confirmation details.
    if confirmation.user_id != user.id:
        raise GuardrailViolationError(
            code="CONFIRMATION_OWNERSHIP_DENIED",
            message="The provided confirmation_id does not belong to the authenticated user.",
        )

    if confirmation.used_at is not None:
        raise GuardrailViolationError(
            code="CONFIRMATION_ALREADY_USED",
            message="This confirmation_id has already been used. Request a new preview_order.",
        )

    now = datetime.now(timezone.utc)
    if _ensure_utc(confirmation.expires_at) <= now:
        raise GuardrailViolationError(
            code="CONFIRMATION_EXPIRED",
            message="This confirmation_id has expired. Request a new preview_order.",
        )

    cart = db.query(Cart).filter(Cart.id == confirmation.cart_id, Cart.user_id == user.id).first()
    if not cart or cart.status != "active":
        raise GuardrailViolationError(
            code="CART_NOT_ACTIVE",
            message="The cart associated with this confirmation is no longer active.",
        )

    # Re-validate all safety rules (closed restaurant, diet, allergens, unknown allergen).
    restaurant = _revalidate_cart_safety(db, cart, user)

    # Recalculate cart server-side and ensure zero drift since preview_order.
    current_view = compute_cart_pricing(db, cart, user)
    current_hash = compute_cart_hash(current_view)
    if current_hash != confirmation.cart_hash:
        raise GuardrailViolationError(
            code="CART_MODIFIED_AFTER_PREVIEW",
            message=(
                "Your cart (items, quantities, prices, or address) changed after preview_order. "
                "Please call preview_order again to get a fresh confirmation_id."
            ),
        )

    # High-value (> ₹2,000) additional explicit confirmation requirement.
    high_val_needed = requires_high_value_confirmation(current_view["total_amount"])
    if high_val_needed and not high_value_confirmed:
        raise GuardrailViolationError(
            code="HIGH_VALUE_CONFIRMATION_REQUIRED",
            message=(
                f"Order total ₹{current_view['total_amount']} exceeds ₹{settings.HIGH_VALUE_THRESHOLD}. "
                "Explicit secondary confirmation (high_value_confirmed=true) is required."
            ),
            details={
                "total_amount": current_view["total_amount"],
                "threshold": settings.HIGH_VALUE_THRESHOLD,
            },
        )

    # Atomic conditional update to guarantee single-use under concurrent requests.
    res = db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.id == cid,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used_at.is_(None),
            OrderConfirmation.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if res.rowcount != 1:
        db.rollback()
        raise GuardrailViolationError(
            code="CONFIRMATION_ALREADY_USED",
            message="This confirmation_id could not be consumed (already used or expired).",
        )
    db.expire(confirmation)

    order = Order(
        id=generate_order_id(),
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=confirmation.id,
        status="PLACED",
        delivery_address=current_view["delivery_address"],
        delivery_city=user.city,
        subtotal=current_view["subtotal"],
        delivery_fee=current_view["delivery_fee"],
        taxes=current_view["taxes"],
        total_amount=current_view["total_amount"],
        eta_minutes=int(current_view["eta_minutes"] or 25),
        distance_km=float(current_view["distance_km"] or 0.0),
        distance_source=str(current_view["distance_source"] or "default_fallback"),
        high_value_confirmed=bool(high_val_needed and high_value_confirmed),
        status_history=[
            {
                "status": "PLACED",
                "at": now.isoformat(),
                "note": "Order placed after explicit user confirmation.",
            }
        ],
    )
    db.add(order)
    db.flush()

    for item in current_view["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name_snapshot=item["name"],
                veg_type_snapshot=item["veg_type"],
                allergens_snapshot=item["allergens"],
                unit_price=item["unit_price"],
                quantity=item["quantity"],
                line_total=item["line_total"],
            )
        )

    # Mark cart as ordered so a fresh active cart is created for future orders.
    cart.status = "ordered"
    db.commit()
    db.refresh(order)
    return serialize_order(order, restaurant=restaurant)


def list_user_orders(db: Session, user: User) -> list[dict[str, Any]]:
    orders = (
        db.query(Order)
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return [serialize_order(o) for o in orders]


def track_order(db: Session, user: User, order_id: str) -> dict[str, Any]:
    oid = (order_id or "").strip().upper()
    order = db.query(Order).filter(Order.id == oid, Order.user_id == user.id).first()
    if not order:
        raise GuardrailViolationError(
            code="ORDER_NOT_FOUND",
            message=f"Order '{order_id}' was not found for the authenticated user.",
        )
    return serialize_order(order)


def cancel_order(
    db: Session,
    user: User,
    order_id: str,
    reason: Optional[str] = None,
) -> dict[str, Any]:
    oid = (order_id or "").strip().upper()
    order = db.query(Order).filter(Order.id == oid, Order.user_id == user.id).first()
    if not order:
        raise GuardrailViolationError(
            code="ORDER_NOT_FOUND",
            message=f"Order '{order_id}' was not found for the authenticated user.",
        )
    if "CANCELLED" not in VALID_TRANSITIONS.get(order.status, []):
        raise GuardrailViolationError(
            code="INVALID_STATUS_TRANSITION",
            message=f"Order '{order.id}' in status '{order.status}' cannot be cancelled.",
            details={"current_status": order.status, "requested_status": "CANCELLED"},
        )

    now = datetime.now(timezone.utc)
    clean_reason = (reason or "Cancelled by user").strip()[:300]
    order.status = "CANCELLED"
    order.cancelled_reason = clean_reason
    history = list(order.status_history or [])
    history.append({"status": "CANCELLED", "at": now.isoformat(), "note": clean_reason})
    order.status_history = history
    db.commit()
    db.refresh(order)
    return serialize_order(order)


def advance_order_status(
    db: Session,
    user: User,
    order_id: str,
    target_status: Optional[str] = None,
) -> dict[str, Any]:
    oid = (order_id or "").strip().upper()
    order = db.query(Order).filter(Order.id == oid, Order.user_id == user.id).first()
    if not order:
        raise GuardrailViolationError(
            code="ORDER_NOT_FOUND",
            message=f"Order '{order_id}' was not found for the authenticated user.",
        )

    if target_status is None:
        if order.status not in LIFECYCLE_ORDER[:-1]:
            raise GuardrailViolationError(
                code="INVALID_STATUS_TRANSITION",
                message=f"Order '{order.id}' in status '{order.status}' cannot be advanced further.",
            )
        next_status = LIFECYCLE_ORDER[LIFECYCLE_ORDER.index(order.status) + 1]
    else:
        next_status = target_status.strip().upper()
        if next_status not in VALID_TRANSITIONS.get(order.status, []):
            raise GuardrailViolationError(
                code="INVALID_STATUS_TRANSITION",
                message=f"Cannot transition order '{order.id}' from '{order.status}' to '{next_status}'.",
                details={
                    "current_status": order.status,
                    "requested_status": next_status,
                    "allowed_next": VALID_TRANSITIONS.get(order.status, []),
                },
            )

    notes = {
        "ACCEPTED": "Restaurant accepted your order.",
        "PREPARING": "Kitchen has started preparing your dishes.",
        "OUT_FOR_DELIVERY": "Delivery partner picked up your order.",
        "DELIVERED": "Order delivered. Enjoy your meal!",
        "CANCELLED": "Order cancelled.",
    }
    now = datetime.now(timezone.utc)
    order.status = next_status
    history = list(order.status_history or [])
    history.append(
        {
            "status": next_status,
            "at": now.isoformat(),
            "note": notes.get(next_status, f"Moved to {next_status}."),
        }
    )
    order.status_history = history
    db.commit()
    db.refresh(order)
    return serialize_order(order)
