"""Deterministic natural-language search filter parser for Twiggy Browse.

Extracts structured filters (city, cuisine, veg/jain, spice level, max price,
max ETA, min rating, excluded allergens, dish/name keywords) so users can type
preferences naturally (e.g. "spicy veg south indian under 300 in 35 mins no dairy")
without waiting on or failing when an external LLM key is unavailable.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from app.services.guardrails import normalize_allergen

KNOWN_CITIES = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "mumbai": "Mumbai",
    "delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "chennai": "Chennai",
    "pune": "Pune",
}

KNOWN_CUISINES = {
    "south indian": "South Indian",
    "north indian": "North Indian",
    "chinese": "Chinese",
    "biryani": "Biryani",
    "desserts": "Desserts",
    "dessert": "Desserts",
    "sweet": "Desserts",
    "sweets": "Desserts",
    "street food": "Street Food",
    "chaat": "Street Food",
    "healthy": "Healthy",
    "seafood": "Seafood",
}

ALLERGEN_TRIGGERS = [
    "peanut", "peanuts", "groundnut", "groundnuts",
    "tree nut", "tree nuts", "tree_nut", "nut", "nuts", "almond", "cashew", "walnut",
    "dairy", "milk", "lactose", "cheese", "paneer",
    "gluten", "wheat", "maida",
    "soy", "soya", "soybean", "tofu",
    "egg", "eggs",
    "shellfish", "prawn", "prawns", "shrimp", "crab",
]

# Common stopwords stripped before forming dish keyword query.
STOP_WORDS = {
    "i", "me", "my", "want", "need", "show", "find", "get", "order", "give",
    "something", "some", "any", "food", "dish", "dishes", "meal", "lunch",
    "dinner", "breakfast", "snack", "snacks", "under", "below", "less", "than",
    "within", "max", "maximum", "budget", "rs", "inr", "rupees", "rupee",
    "in", "min", "mins", "minute", "minutes", "arriving", "delivered", "fast",
    "quick", "please", "with", "without", "no", "free", "from", "near", "open",
    "now", "and", "or", "the", "a", "an", "for", "of", "to", "that", "is", "am",
    "are", "very", "not", "allergic", "allergy", "avoid", "prefer", "friendly",
    "only", "veg", "vegetarian", "nonveg", "non", "jain", "egg", "eggetarian",
    "spicy", "mild", "medium", "light", "hot", "rating", "rated", "above", "good",
    "best", "top", "restaurants", "restaurant", "places", "place",
}


def parse_nlp_query(text: str, default_city: Optional[str] = None) -> dict[str, Any]:
    raw = (text or "").strip()
    lower = raw.lower()
    filters: dict[str, Any] = {
        "raw_query": raw,
        "city": default_city,
        "cuisine": None,
        "query": None,
        "veg_only": None,
        "jain_friendly": None,
        "max_price": None,
        "min_rating": None,
        "min_spice_level": None,
        "max_spice_level": None,
        "max_eta_minutes": None,
        "open_only": False,
        "exclude_allergens": [],
    }
    tags: list[str] = []

    if not raw:
        return {"filters": filters, "tags": tags}

    # City
    for k, canonical in KNOWN_CITIES.items():
        if re.search(rf"\b{re.escape(k)}\b", lower):
            filters["city"] = canonical
            tags.append(f"City: {canonical}")
            break

    # Cuisine
    for k, canonical in KNOWN_CUISINES.items():
        if re.search(rf"\b{re.escape(k)}\b", lower):
            filters["cuisine"] = canonical
            tags.append(f"Cuisine: {canonical}")
            break

    # Diet hints
    if re.search(r"\bjain\b", lower):
        filters["jain_friendly"] = True
        filters["veg_only"] = True
        tags.append("Jain-friendly")
    elif re.search(r"\bnon[-\s]?veg\b", lower):
        filters["veg_only"] = False
        tags.append("Non-veg")
    elif re.search(r"\b(veg|vegetarian)\b", lower):
        filters["veg_only"] = True
        tags.append("Veg only")

    # Max price ("under 300", "below ₹400", "budget 250", "rs 350", "<= 300")
    m_price = re.search(
        r"(?:under|below|less\s+than|max|within|budget|upto|up\s+to|<=?)\s*(?:rs\.?|inr|₹)?\s*(\d{2,4})\b",
        lower,
    )
    if not m_price:
        m_price = re.search(r"(?:rs\.?|inr|₹)\s*(\d{2,4})\b", lower)
    if m_price:
        val = int(m_price.group(1))
        if val >= 50:
            filters["max_price"] = val
            tags.append(f"Under ₹{val}")

    # Max ETA ("in 30 mins", "within 25 minutes", "fast", "quick")
    m_eta = re.search(r"(?:in|within|under|below)\s*(\d{1,3})\s*(?:min|mins|minute|minutes)\b", lower)
    if m_eta:
        eta_val = int(m_eta.group(1))
        if 10 <= eta_val <= 180:
            filters["max_eta_minutes"] = eta_val
            tags.append(f"ETA ≤ {eta_val}m")
    elif re.search(r"\b(fast|quick|express|asap)\b", lower):
        filters["max_eta_minutes"] = 35
        tags.append("Fast (≤ 35m)")

    # Min rating ("4+ rating", "rated above 4.2", "top rated", "best")
    m_rat = re.search(r"(?:rating|rated)\s*(?:above|over|>=?)\s*(\d(?:\.\d)?)|(\d(?:\.\d)?)\s*\+\s*rat", lower)
    if m_rat:
        r_val = float(m_rat.group(1) or m_rat.group(2))
        if 0 < r_val <= 5:
            filters["min_rating"] = r_val
            tags.append(f"Rating ≥ {r_val}")
    elif re.search(r"\b(top\s+rated|best|highly\s+rated)\b", lower):
        filters["min_rating"] = 4.2
        tags.append("Top rated (≥ 4.2)")

    # Spice level
    if re.search(r"\b(not\s+spicy|mild|less\s+spicy|light|non[-\s]?spicy)\b", lower):
        filters["max_spice_level"] = 2
        tags.append("Mild (spice ≤ 2)")
    elif re.search(r"\b(medium\s+spice|medium\s+spicy)\b", lower):
        filters["min_spice_level"] = 2
        filters["max_spice_level"] = 3
        tags.append("Medium spice (2–3)")
    elif re.search(r"\b(spicy|extra\s+spicy|hot|fiery)\b", lower):
        filters["min_spice_level"] = 3
        tags.append("Spicy (≥ 3)")

    # Open now
    if re.search(r"\bopen(\s+now)?\b", lower):
        filters["open_only"] = True
        tags.append("Open now")

    # Excluded allergens ("no peanuts", "without dairy", "dairy free", "allergic to soy")
    excluded: list[str] = []
    for alg in ALLERGEN_TRIGGERS:
        pat = rf"(?:no|without|free\s+of|avoid|allergic\s+to)\s+{re.escape(alg)}\b|\b{re.escape(alg)}[-\s]?free\b"
        if re.search(pat, lower):
            norm = normalize_allergen(alg)
            if norm and norm not in excluded:
                excluded.append(norm)
                tags.append(f"No {norm.replace('_', ' ')}")
    filters["exclude_allergens"] = excluded

    # Residual dish/restaurant keywords
    cleaned = lower
    cleaned = re.sub(r"\b(" + "|".join(re.escape(k) for k in KNOWN_CITIES) + r")\b", " ", cleaned)
    cleaned = re.sub(r"\b(" + "|".join(re.escape(k) for k in KNOWN_CUISINES) + r")\b", " ", cleaned)
    cleaned = re.sub(r"[^a-z\s]", " ", cleaned)
    keywords = [w for w in cleaned.split() if w not in STOP_WORDS and len(w) > 2]
    # Remove words that matched excluded allergens
    alg_words = {w for a in excluded for w in (a, a + "s", a.replace("_", ""))}
    keywords = [w for w in keywords if w not in alg_words]
    if keywords:
        filters["query"] = " ".join(keywords[:3])
        tags.append(f'Keyword: "{filters["query"]}"')

    return {"filters": filters, "tags": tags}
