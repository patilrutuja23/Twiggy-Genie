from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.commerce import (
    AddToCartRequest,
    AdvanceOrderStatusRequest,
    CancelOrderRequest,
    PlaceOrderRequest,
    UpdateCartAddressRequest,
    UpdateCartItemRequest,
)
from app.security.auth import get_current_user
from app.services import cart as cart_svc
from app.services import catalog as catalog_svc
from app.services import orders as order_svc
from app.services.guardrails import GuardrailViolationError
from app.services.nlp_search import parse_nlp_query

router = APIRouter(prefix="/api", tags=["commerce"])


def _handle_guardrail(exc: GuardrailViolationError) -> HTTPException:
    status_code = status.HTTP_400_BAD_REQUEST
    if exc.code in ("CONFIRMATION_OWNERSHIP_DENIED",):
        status_code = status.HTTP_403_FORBIDDEN
    elif exc.code in ("ORDER_NOT_FOUND", "DISH_NOT_FOUND", "RESTAURANT_NOT_FOUND", "CART_ITEM_NOT_FOUND"):
        status_code = status.HTTP_404_NOT_FOUND
    elif exc.code in ("CONFIRMATION_ALREADY_USED", "CONFIRMATION_EXPIRED", "CART_MODIFIED_AFTER_PREVIEW", "RESTAURANT_MISMATCH", "INVALID_STATUS_TRANSITION"):
        status_code = status.HTTP_409_CONFLICT
    elif exc.code in ("DIET_VIOLATION", "ALLERGEN_VIOLATION", "UNKNOWN_ALLERGEN_INFO", "RESTAURANT_CLOSED", "HIGH_VALUE_CONFIRMATION_REQUIRED"):
        status_code = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)

    return HTTPException(
        status_code=status_code,
        detail={"code": exc.code, "message": exc.message, "details": exc.details},
    )


@router.get("/restaurants")
def list_restaurants(
    city: Optional[str] = Query(default=None),
    cuisine: Optional[str] = Query(default=None),
    query: Optional[str] = Query(default=None),
    veg_only: Optional[bool] = Query(default=None),
    jain_friendly: Optional[bool] = Query(default=None),
    max_price: Optional[int] = Query(default=None, gt=0),
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    spice_level: Optional[int] = Query(default=None, ge=0, le=5, description="Maximum spice level (0-5) alias."),
    max_spice_level: Optional[int] = Query(default=None, ge=0, le=5),
    min_spice_level: Optional[int] = Query(default=None, ge=0, le=5),
    max_eta_minutes: Optional[int] = Query(default=None, gt=0),
    open_only: bool = Query(default=False),
    respect_user_diet: bool = Query(default=False),
    respect_user_allergens: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    effective_max_spice = max_spice_level if max_spice_level is not None else spice_level
    results = catalog_svc.search_restaurants(
        db,
        current_user,
        city=city,
        cuisine=cuisine,
        query=query,
        veg_only=veg_only,
        jain_friendly=jain_friendly,
        max_price=max_price,
        min_rating=min_rating,
        max_spice_level=effective_max_spice,
        min_spice_level=min_spice_level,
        max_eta_minutes=max_eta_minutes,
        open_only=open_only,
        respect_user_diet=respect_user_diet,
        respect_user_allergens=respect_user_allergens,
        limit=limit,
    )
    return {"count": len(results), "restaurants": results}


@router.get("/restaurants/smart-search")
def smart_search_restaurants(
    q: str = Query(default="", max_length=400),
    city: Optional[str] = Query(default=None),
    open_only: bool = Query(default=False),
    respect_user_diet: bool = Query(default=True),
    respect_user_allergens: bool = Query(default=True),
    limit: int = Query(default=30, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Natural-language preference search over the real restaurant/dish catalog."""
    parsed = parse_nlp_query(q, default_city=city or current_user.city)
    f = parsed["filters"]
    results = catalog_svc.search_restaurants(
        db,
        current_user,
        city=f["city"],
        cuisine=f["cuisine"],
        query=f["query"],
        veg_only=f["veg_only"],
        jain_friendly=f["jain_friendly"],
        max_price=f["max_price"],
        min_rating=f["min_rating"],
        min_spice_level=f["min_spice_level"],
        max_spice_level=f["max_spice_level"],
        max_eta_minutes=f["max_eta_minutes"],
        open_only=open_only or f["open_only"],
        respect_user_diet=respect_user_diet,
        respect_user_allergens=respect_user_allergens,
        exclude_allergens=f["exclude_allergens"] or None,
        limit=limit,
    )
    return {
        "count": len(results),
        "parsed_filters": f,
        "extracted_tags": parsed["tags"],
        "restaurants": results,
    }


@router.get("/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    veg_only: Optional[bool] = Query(default=None),
    jain_friendly: Optional[bool] = Query(default=None),
    max_price: Optional[int] = Query(default=None, gt=0),
    max_spice_level: Optional[int] = Query(default=None, ge=0, le=5),
    min_spice_level: Optional[int] = Query(default=None, ge=0, le=5),
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    safe_for_user_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return catalog_svc.get_restaurant_menu(
            db,
            current_user,
            restaurant_id,
            veg_only=veg_only,
            jain_friendly=jain_friendly,
            max_price=max_price,
            max_spice_level=max_spice_level,
            min_spice_level=min_spice_level,
            min_rating=min_rating,
            safe_for_user_only=safe_for_user_only,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/cart")
def get_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return cart_svc.view_cart(db, current_user)


@router.post("/cart/items")
def add_cart_item(
    payload: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return cart_svc.add_item_to_cart(
            db,
            current_user,
            payload.dish_id,
            quantity=payload.quantity,
            replace_cart_if_different_restaurant=payload.replace_cart,
        )
    except GuardrailViolationError as exc:
        raise _handle_guardrail(exc) from exc


@router.patch("/cart/items/{dish_id}")
def update_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return cart_svc.update_cart_item_quantity(
            db, current_user, dish_id, quantity=payload.quantity
        )
    except GuardrailViolationError as exc:
        raise _handle_guardrail(exc) from exc


@router.delete("/cart/items/{dish_id}")
def remove_cart_item(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return cart_svc.remove_item_from_cart(db, current_user, dish_id)
    except GuardrailViolationError as exc:
        raise _handle_guardrail(exc) from exc


@router.delete("/cart")
def clear_user_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return cart_svc.clear_cart(db, current_user)


@router.put("/cart/address")
def update_cart_address(
    payload: UpdateCartAddressRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return cart_svc.update_cart_delivery_address(
        db,
        current_user,
        delivery_address=payload.delivery_address,
        delivery_lat=payload.delivery_lat,
        delivery_lng=payload.delivery_lng,
    )


@router.post("/orders/preview")
def preview_user_order(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return order_svc.preview_order(db, current_user)
    except GuardrailViolationError as exc:
        raise _handle_guardrail(exc) from exc


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def place_user_order(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return order_svc.place_order(
            db,
            current_user,
            payload.confirmation_id,
            high_value_confirmed=payload.high_value_confirmed,
        )
    except GuardrailViolationError as exc:
        raise _handle_guardrail(exc) from exc


@router.get("/orders")
def list_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    orders = order_svc.list_user_orders(db, current_user)
    return {"count": len(orders), "orders": orders}


@router.get("/orders/{order_id}")
def get_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return order_svc.track_order(db, current_user, order_id)
    except GuardrailViolationError as exc:
        raise _handle_guardrail(exc) from exc


@router.post("/orders/{order_id}/cancel")
def cancel_user_order(
    order_id: str,
    payload: CancelOrderRequest = CancelOrderRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return order_svc.cancel_order(db, current_user, order_id, reason=payload.reason)
    except GuardrailViolationError as exc:
        raise _handle_guardrail(exc) from exc


@router.post("/orders/{order_id}/advance")
def advance_order(
    order_id: str,
    payload: AdvanceOrderStatusRequest = AdvanceOrderStatusRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return order_svc.advance_order_status(
            db, current_user, order_id, target_status=payload.target_status
        )
    except GuardrailViolationError as exc:
        raise _handle_guardrail(exc) from exc
