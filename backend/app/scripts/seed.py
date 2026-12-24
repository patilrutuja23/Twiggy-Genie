"""Idempotent database seeding script for Twiggy Genie.

Reads canonical JSON files from dataset/twiggy_genie_v1/ without altering
any record or ID (R001–R120 and D0001–D3000).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy.orm import Session

# Ensure `backend/` is on sys.path when executed directly.
BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.models.catalog import Dish, Restaurant


def load_dataset(dataset_dir: Path) -> tuple[list[dict], list[dict]]:
    rest_path = dataset_dir / "restaurants.json"
    dish_path = dataset_dir / "dishes.json"
    if not rest_path.exists():
        raise FileNotFoundError(f"Missing restaurants.json at {rest_path}")
    if not dish_path.exists():
        raise FileNotFoundError(f"Missing dishes.json at {dish_path}")

    with rest_path.open(encoding="utf-8") as f:
        restaurants = json.load(f)
    with dish_path.open(encoding="utf-8") as f:
        dishes = json.load(f)
    return restaurants, dishes


def seed_database(db: Session, dataset_dir: Path | None = None) -> dict[str, int]:
    target_dir = dataset_dir or Path(settings.DATASET_DIR)
    restaurants_data, dishes_data = load_dataset(target_dir)

    existing_rest_ids = {row[0] for row in db.query(Restaurant.id).all()}
    existing_dish_ids = {row[0] for row in db.query(Dish.id).all()}

    r_inserted = 0
    r_updated = 0
    for r in restaurants_data:
        if r["id"] in existing_rest_ids:
            obj = db.get(Restaurant, r["id"])
            if obj:
                obj.name = r["name"]
                obj.city = r["city"]
                obj.cuisine = r["cuisine"]
                obj.description = r["description"]
                obj.lat = float(r["lat"])
                obj.lng = float(r["lng"])
                obj.rating = float(r["rating"])
                obj.open_hours = r["open_hours"]
                obj.is_open = bool(r["is_open"])
                obj.price_band = int(r["price_band"])
                r_updated += 1
        else:
            db.add(
                Restaurant(
                    id=r["id"],
                    name=r["name"],
                    city=r["city"],
                    cuisine=r["cuisine"],
                    description=r["description"],
                    lat=float(r["lat"]),
                    lng=float(r["lng"]),
                    rating=float(r["rating"]),
                    open_hours=r["open_hours"],
                    is_open=bool(r["is_open"]),
                    price_band=int(r["price_band"]),
                )
            )
            r_inserted += 1

    db.flush()

    d_inserted = 0
    d_updated = 0
    for d in dishes_data:
        if d["id"] in existing_dish_ids:
            obj = db.get(Dish, d["id"])
            if obj:
                obj.restaurant_id = d["restaurant_id"]
                obj.name = d["name"]
                obj.veg_type = d["veg_type"]
                obj.jain_friendly = bool(d["jain_friendly"])
                obj.spice_level = int(d["spice_level"])
                obj.allergens = list(d["allergens"]) if d["allergens"] is not None else None
                obj.price = int(d["price"])
                obj.prep_minutes = int(d["prep_minutes"])
                obj.rating = float(d["rating"])
                d_updated += 1
        else:
            db.add(
                Dish(
                    id=d["id"],
                    restaurant_id=d["restaurant_id"],
                    name=d["name"],
                    veg_type=d["veg_type"],
                    jain_friendly=bool(d["jain_friendly"]),
                    spice_level=int(d["spice_level"]),
                    allergens=list(d["allergens"]) if d["allergens"] is not None else None,
                    price=int(d["price"]),
                    prep_minutes=int(d["prep_minutes"]),
                    rating=float(d["rating"]),
                )
            )
            d_inserted += 1

    db.commit()

    return {
        "restaurants_inserted": r_inserted,
        "restaurants_updated": r_updated,
        "restaurants_total": db.query(Restaurant).count(),
        "dishes_inserted": d_inserted,
        "dishes_updated": d_updated,
        "dishes_total": db.query(Dish).count(),
    }


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        stats = seed_database(db)
        print("Seeding complete:", json.dumps(stats, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
