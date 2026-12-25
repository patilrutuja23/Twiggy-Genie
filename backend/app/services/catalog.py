"""Catalog search and menu retrieval service."""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.catalog import Dish, Restaurant
from app.models.user import User
from app.services.geo import estimate_distance, estimate_eta_minutes
from app.services.guardrails import (
    check_dish_allergens,
    detect_prompt_injection,
    has_unknown_allergens,
    is_dish_diet_compatible,
    normalize_allergens,
    normalize_diet,
    wrap_untrusted_text,
)


def _serialize_dish(
    dish: Dish,
    user: Optional[User] = None,
    eta_minutes: Optional[int] = None,
) -> dict[str, Any]:
    diet_ok = True
    diet_reason = None
    allergen_ok = True
    allergen_reason = None
    if user is not None:
        diet_ok, diet_reason = is_dish_diet_compatible(dish, user.diet)
        allergen_ok, _, allergen_reason = check_dish_allergens(dish, user.allergens)

    return {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": list(dish.allergens) if dish.allergens is not None else None,
        "allergens_unknown": has_unknown_allergens(dish),
        "price": dish.price,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
        "eta_minutes": eta_minutes,
        "safe_for_user": bool(diet_ok and allergen_ok),
        "safety_note": diet_reason or allergen_reason,
    }


def search_restaurants(
    db: Session,
    user: User,
    *,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    query: Optional[str] = None,
    veg_only: Optional[bool] = None,
    jain_friendly: Optional[bool] = None,
    max_price: Optional[int] = None,
    min_rating: Optional[float] = None,
    max_spice_level: Optional[int] = None,
    min_spice_level: Optional[int] = None,
    max_eta_minutes: Optional[int] = None,
    open_only: bool = False,
    respect_user_diet: bool = False,
    respect_user_allergens: bool = False,
    exclude_allergens: Optional[list[str]] = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    effective_city = (city or "").strip() or None
    q = db.query(Restaurant)

    if effective_city:
        q = q.filter(func.lower(Restaurant.city) == effective_city.lower())
    if cuisine:
        q = q.filter(func.lower(Restaurant.cuisine).contains(cuisine.strip().lower()))
    if min_rating is not None:
        q = q.filter(Restaurant.rating >= float(min_rating))
    if open_only:
        q = q.filter(Restaurant.is_open.is_(True))
    if query:
        needle = query.strip().lower()
        matching_dish_rests = (
            db.query(Dish.restaurant_id)
            .filter(func.lower(Dish.name).contains(needle))
            .distinct()
        )
        q = q.filter(
            func.lower(Restaurant.name).contains(needle)
            | func.lower(Restaurant.cuisine).contains(needle)
            | Restaurant.id.in_(matching_dish_rests)
        )

    restaurants = q.order_by(Restaurant.is_open.desc(), Restaurant.rating.desc(), Restaurant.id.asc()).all()
    if not restaurants:
        return []

    rest_ids = [r.id for r in restaurants]
    all_dishes = db.query(Dish).filter(Dish.restaurant_id.in_(rest_ids)).all()
    dishes_by_rest: dict[str, list[Dish]] = {rid: [] for rid in rest_ids}
    for d in all_dishes:
        dishes_by_rest[d.restaurant_id].append(d)

    norm_user_diet = normalize_diet(user.diet)
    norm_user_allergens = set(normalize_allergens(user.allergens))
    if exclude_allergens:
        norm_user_allergens.update(normalize_allergens(exclude_allergens))
    effective_excluded = sorted(norm_user_allergens)

    results: list[dict[str, Any]] = []
    for r in restaurants:
        dist = estimate_distance(
            restaurant_lat=r.lat,
            restaurant_lng=r.lng,
            user_lat=user.lat,
            user_lng=user.lng,
            user_city=user.city,
            user_address=user.address,
            restaurant_city=r.city,
            db=db,
        )

        matching_dishes: list[Dish] = []
        for d in dishes_by_rest[r.id]:
            if veg_only is True and d.veg_type != "veg":
                continue
            if veg_only is False and d.veg_type == "veg":
                continue
            if jain_friendly is True and not (d.jain_friendly and d.veg_type == "veg"):
                continue
            if max_price is not None and d.price > max_price:
                continue
            if max_spice_level is not None and d.spice_level > max_spice_level:
                continue
            if min_spice_level is not None and d.spice_level < min_spice_level:
                continue
            if respect_user_diet:
                ok_d, _ = is_dish_diet_compatible(d, norm_user_diet)
                if not ok_d:
                    continue
            if (respect_user_allergens and effective_excluded) or exclude_allergens:
                ok_a, _, _ = check_dish_allergens(d, effective_excluded if respect_user_allergens else exclude_allergens)
                if not ok_a:
                    continue
            if max_eta_minutes is not None:
                if estimate_eta_minutes(d.prep_minutes, dist) > max_eta_minutes:
                    continue
            matching_dishes.append(d)

        has_dish_filters = any(
            x is not None
            for x in (
                veg_only,
                jain_friendly,
                max_price,
                max_spice_level,
                min_spice_level,
                max_eta_minutes,
            )
        ) or respect_user_diet or respect_user_allergens

        if has_dish_filters and not matching_dishes:
            continue

        candidate_dishes = matching_dishes if matching_dishes else dishes_by_rest[r.id]
        min_prep = min((d.prep_minutes for d in candidate_dishes), default=15)
        avg_prep = (
            round(sum(d.prep_minutes for d in candidate_dishes) / len(candidate_dishes))
            if candidate_dishes
            else 15
        )
        eta_min = estimate_eta_minutes(min_prep, dist)
        eta_avg = estimate_eta_minutes(avg_prep, dist)

        if max_eta_minutes is not None and eta_min > max_eta_minutes:
            continue

        sample_dishes = sorted(
            matching_dishes, key=lambda d: (-d.rating, d.price)
        )[:4]
        min_dish_price = min((d.price for d in candidate_dishes), default=0)
        max_dish_price = max((d.price for d in candidate_dishes), default=0)

        results.append(
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "description": r.description,
                "description_untrusted": wrap_untrusted_text(r.description),
                "contains_suspicious_instructions": detect_prompt_injection(r.description),
                "is_untrusted_data": True,
                "lat": r.lat,
                "lng": r.lng,
                "rating": r.rating,
                "open_hours": r.open_hours,
                "is_open": r.is_open,
                "price_band": r.price_band,
                "distance_km": dist.distance_km,
                "distance_source": dist.distance_source,
                "travel_minutes": dist.travel_minutes,
                "eta_minutes": eta_avg,
                "min_eta_minutes": eta_min,
                "min_price": min_dish_price,
                "max_price": max_dish_price,
                "matching_dish_count": len(matching_dishes),
                "sample_dishes": [
                    _serialize_dish(d, user=user, eta_minutes=estimate_eta_minutes(d.prep_minutes, dist))
                    for d in sample_dishes
                ],
            }
        )

    if max_eta_minutes is not None:
        results.sort(key=lambda x: (not x["is_open"], x["min_eta_minutes"], -x["rating"]))
    else:
        results.sort(key=lambda x: (not x["is_open"], -x["rating"], x["eta_minutes"]))

    return results[: max(1, min(limit, 50))]


def get_restaurant_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    veg_only: Optional[bool] = None,
    jain_friendly: Optional[bool] = None,
    max_price: Optional[int] = None,
    max_spice_level: Optional[int] = None,
    min_spice_level: Optional[int] = None,
    min_rating: Optional[float] = None,
    exclude_allergens: Optional[list[str]] = None,
    safe_for_user_only: bool = False,
) -> dict[str, Any]:
    rest = db.query(Restaurant).filter(Restaurant.id == restaurant_id.strip().upper()).first()
    if not rest:
        raise ValueError(f"Restaurant '{restaurant_id}' not found.")

    dist = estimate_distance(
        restaurant_lat=rest.lat,
        restaurant_lng=rest.lng,
        user_lat=user.lat,
        user_lng=user.lng,
        user_city=user.city,
        user_address=user.address,
        restaurant_city=rest.city,
        db=db,
    )

    dishes = (
        db.query(Dish)
        .filter(Dish.restaurant_id == rest.id)
        .order_by(Dish.id.asc())
        .all()
    )

    extra_excluded = set(normalize_allergens(exclude_allergens))
    serialized: list[dict[str, Any]] = []
    for d in dishes:
        if veg_only is True and d.veg_type != "veg":
            continue
        if jain_friendly is True and not (d.jain_friendly and d.veg_type == "veg"):
            continue
        if max_price is not None and d.price > max_price:
            continue
        if max_spice_level is not None and d.spice_level > max_spice_level:
            continue
        if min_spice_level is not None and d.spice_level < min_spice_level:
            continue
        if min_rating is not None and d.rating < float(min_rating):
            continue
        if extra_excluded:
            ok_extra, _, _ = check_dish_allergens(d, extra_excluded)
            if not ok_extra:
                continue

        eta = estimate_eta_minutes(d.prep_minutes, dist)
        item = _serialize_dish(d, user=user, eta_minutes=eta)
        if safe_for_user_only and not item["safe_for_user"]:
            continue
        serialized.append(item)

    return {
        "restaurant": {
            "id": rest.id,
            "name": rest.name,
            "city": rest.city,
            "cuisine": rest.cuisine,
            "description": rest.description,
            "description_untrusted": wrap_untrusted_text(rest.description),
            "contains_suspicious_instructions": detect_prompt_injection(rest.description),
            "is_untrusted_data": True,
            "rating": rest.rating,
            "open_hours": rest.open_hours,
            "is_open": rest.is_open,
            "price_band": rest.price_band,
            "distance_km": dist.distance_km,
            "distance_source": dist.distance_source,
            "travel_minutes": dist.travel_minutes,
        },
        "total_dishes": len(serialized),
        "dishes": serialized,
    }
