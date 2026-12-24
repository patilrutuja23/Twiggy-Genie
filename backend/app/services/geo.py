"""Distance and delivery ETA calculations.

Formula:
    ETA (minutes) = prep_minutes + travel_minutes
    travel_minutes = max(8, round(distance_km * 3.5))

Distance uses the Haversine formula between restaurant (lat, lng) and the user's
delivery location. When exact delivery coordinates are unavailable and no geocoder
is configured, a deterministic city-centroid fallback is used (never pretending to
have exact street-level coordinates) and clearly labelled via `distance_source`.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.catalog import Restaurant

# Static backup centroids derived from dataset means in case DB query isn't provided.
CITY_CENTROIDS_FALLBACK: dict[str, tuple[float, float]] = {
    "bengaluru": (12.96801, 77.58710),
    "chennai": (13.06893, 80.27467),
    "delhi": (28.62248, 77.21457),
    "hyderabad": (17.38923, 78.48036),
    "mumbai": (19.05897, 72.87822),
    "pune": (18.51159, 73.87447),
}


@dataclass(frozen=True)
class DistanceEstimate:
    distance_km: float
    travel_minutes: int
    distance_source: str  # "coordinates" | "city_centroid_fallback" | "default_fallback"


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return r * c


def travel_minutes_from_km(distance_km: float) -> int:
    # Approx ~17 km/h city delivery speed + minimum dispatch buffer.
    return max(8, round(distance_km * 3.5))


def _resolve_city_centroid(city: str, db: Optional[Session] = None) -> Optional[tuple[float, float]]:
    key = (city or "").strip().lower()
    if not key:
        return None
    if db is not None:
        row = (
            db.query(func.avg(Restaurant.lat), func.avg(Restaurant.lng))
            .filter(func.lower(Restaurant.city) == key)
            .first()
        )
        if row and row[0] is not None and row[1] is not None:
            return (float(row[0]), float(row[1]))
    return CITY_CENTROIDS_FALLBACK.get(key)


def _deterministic_address_jitter(address: str, city: str) -> tuple[float, float]:
    """Small deterministic offset (+/- ~0.015 deg) keyed on address+city."""
    if not (address or "").strip():
        return (0.0, 0.0)
    digest = hashlib.sha256(f"{city.lower()}|{address.strip().lower()}".encode("utf-8")).digest()
    dlat = ((digest[0] / 255.0) - 0.5) * 0.03
    dlng = ((digest[1] / 255.0) - 0.5) * 0.03
    return (dlat, dlng)


def estimate_distance(
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: Optional[float],
    user_lng: Optional[float],
    user_city: str,
    user_address: str = "",
    restaurant_city: str = "",
    db: Optional[Session] = None,
) -> DistanceEstimate:
    if user_lat is not None and user_lng is not None:
        dist = round(max(0.2, haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)), 2)
        return DistanceEstimate(
            distance_km=dist,
            travel_minutes=travel_minutes_from_km(dist),
            distance_source="coordinates",
        )

    centroid = _resolve_city_centroid(user_city or restaurant_city, db=db)
    if centroid is not None:
        jlat, jlng = _deterministic_address_jitter(user_address, user_city or restaurant_city)
        raw_dist = haversine_km(
            restaurant_lat,
            restaurant_lng,
            centroid[0] + jlat,
            centroid[1] + jlng,
        )
        # Keep city fallback realistic for cross-city restaurant browsing too
        if restaurant_city and user_city and restaurant_city.lower() != user_city.lower():
            dist = round(max(0.5, raw_dist), 2)
        else:
            dist = round(min(max(raw_dist, 0.8), 12.0), 2)
        return DistanceEstimate(
            distance_km=dist,
            travel_minutes=travel_minutes_from_km(dist),
            distance_source="city_centroid_fallback",
        )

    # Last-resort deterministic fallback when neither coordinates nor city match.
    fallback_km = 3.5
    return DistanceEstimate(
        distance_km=fallback_km,
        travel_minutes=travel_minutes_from_km(fallback_km),
        distance_source="default_fallback",
    )


def estimate_eta_minutes(prep_minutes: int, distance_est: DistanceEstimate) -> int:
    return int(prep_minutes) + int(distance_est.travel_minutes)
