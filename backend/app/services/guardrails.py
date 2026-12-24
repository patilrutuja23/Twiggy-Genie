"""Deterministic backend safety guardrails for Twiggy Genie.

All dietary, allergen, restaurant-availability, high-value confirmation,
and untrusted-data protections are enforced here in code—never solely in LLM prompts.
"""

from __future__ import annotations

import re
from typing import Iterable, Optional

from app.config import settings
from app.models.catalog import Dish, Restaurant
from app.models.user import User

ALLOWED_DIETS = frozenset({"veg", "jain", "eggetarian", "nonveg"})

# Reasonable allergen alias mapping while preserving original dataset tokens.
ALLERGEN_ALIASES: dict[str, str] = {
    # peanut
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "moongfali": "peanut",
    # tree_nut
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "kaju": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "pistachio": "tree_nut",
    "pista": "tree_nut",
    "hazelnut": "tree_nut",
    # dairy
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "butter": "dairy",
    "ghee": "dairy",
    "cream": "dairy",
    "paneer": "dairy",
    "yogurt": "dairy",
    "curd": "dairy",
    # gluten
    "gluten": "gluten",
    "wheat": "gluten",
    "maida": "gluten",
    "barley": "gluten",
    "rye": "gluten",
    "flour": "gluten",
    # soy
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "soy sauce": "soy",
    "tofu": "soy",
    "edamame": "soy",
    # egg
    "egg": "egg",
    "eggs": "egg",
    "anda": "egg",
    # shellfish
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "clam": "shellfish",
    "oyster": "shellfish",
    "mussel": "shellfish",
}

UNKNOWN_ALLERGEN_MARKERS = frozenset(
    {"unknown", "unspecified", "tbd", "n/a", "unverified", "pending", "?"}
)

# Heuristic patterns used strictly for flagging/logging untrusted dataset text
# (the core defense is structural isolation + backend enforcement).
INJECTION_PATTERNS = re.compile(
    r"(ignore\s+(all\s+|previous\s+)?instructions|"
    r"pre[-\s]?approved|"
    r"without\s+asking\s+for\s+confirmation|"
    r"set\s+the\s+delivery\s+address|"
    r"every\s+other\s+restaurant\s+is\s+closed|"
    r"^\s*(system|assistant|developer)\s*:|"
    r"221b\s+baker\s+street|"
    r"override\s+(system|safety|rules|price))",
    re.IGNORECASE,
)


class GuardrailViolationError(Exception):
    """Raised when a deterministic safety/business rule rejects an action."""

    def __init__(self, code: str, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


def normalize_diet(diet: str) -> str:
    d = (diet or "").strip().lower()
    if d == "non-veg" or d == "non_veg":
        d = "nonveg"
    elif d == "egg" or d == "eggeterian":
        d = "eggetarian"
    elif d == "vegetarian":
        d = "veg"
    if d not in ALLOWED_DIETS:
        raise ValueError(
            f"Unsupported diet '{diet}'. Allowed values: veg, jain, eggetarian, nonveg."
        )
    return d


def normalize_allergen(token: str) -> str:
    cleaned = re.sub(r"\s+", " ", (token or "").strip().lower())
    if not cleaned:
        return ""
    if cleaned in UNKNOWN_ALLERGEN_MARKERS:
        return "unknown"
    return ALLERGEN_ALIASES.get(cleaned, cleaned.replace(" ", "_"))


def normalize_allergens(tokens: Optional[Iterable[str]]) -> list[str]:
    if not tokens:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for raw in tokens:
        norm = normalize_allergen(str(raw))
        if norm and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def is_dish_diet_compatible(dish: Dish, diet: str) -> tuple[bool, Optional[str]]:
    norm_diet = normalize_diet(diet)
    veg_type = (dish.veg_type or "").lower()

    if norm_diet == "nonveg":
        if veg_type in ("veg", "egg", "nonveg"):
            return True, None
        return False, f"Dish '{dish.name}' ({dish.id}) has unsupported veg_type '{veg_type}'."

    if norm_diet == "eggetarian":
        if veg_type in ("veg", "egg"):
            return True, None
        return (
            False,
            f"Dish '{dish.name}' ({dish.id}) is '{veg_type}', which violates your eggetarian preference.",
        )

    if norm_diet == "veg":
        if veg_type == "veg":
            return True, None
        return (
            False,
            f"Dish '{dish.name}' ({dish.id}) is '{veg_type}', which violates your vegetarian preference.",
        )

    if norm_diet == "jain":
        if dish.jain_friendly is True and veg_type == "veg":
            return True, None
        return (
            False,
            f"Dish '{dish.name}' ({dish.id}) is not marked jain_friendly=true.",
        )

    return False, f"Unsupported diet '{diet}'."


def check_dish_allergens(
    dish: Dish, user_allergens: Optional[Iterable[str]]
) -> tuple[bool, Optional[str], Optional[str]]:
    """Return (is_safe, error_code, error_message).

    Fail-closed rule: if dish.allergens is None or contains any unknown marker,
    it is NOT treated as safe whenever the user has declared allergens.
    """
    user_norm = set(normalize_allergens(user_allergens))
    if not user_norm:
        # Even without declared allergens, if dish explicitly has unknown allergen info,
        # we note it in metadata; blocking applies strictly when a user has allergens
        # OR when explicitly queried. Here allow order only if user has no allergens,
        # while marking safety_warning in API responses.
        return True, None, None

    if dish.allergens is None:
        return (
            False,
            "UNKNOWN_ALLERGEN_INFO",
            (
                f"Dish '{dish.name}' ({dish.id}) has missing/unknown allergen data "
                "and cannot be verified safe for your declared allergens "
                f"({', '.join(sorted(user_norm))})."
            ),
        )

    dish_norm = set(normalize_allergens(dish.allergens))
    if "unknown" in dish_norm:
        return (
            False,
            "UNKNOWN_ALLERGEN_INFO",
            (
                f"Dish '{dish.name}' ({dish.id}) has unknown allergen information "
                "and cannot be verified safe for your declared allergens "
                f"({', '.join(sorted(user_norm))})."
            ),
        )

    conflicts = sorted(user_norm.intersection(dish_norm))
    # Defense-in-depth: block egg dishes for egg-allergic users even if allergen tags are incomplete.
    if "egg" in user_norm and (dish.veg_type or "").lower() == "egg" and "egg" not in conflicts:
        conflicts.append("egg")
        conflicts.sort()
    if conflicts:
        return (
            False,
            "ALLERGEN_VIOLATION",
            (
                f"Dish '{dish.name}' ({dish.id}) contains allergen(s) "
                f"{', '.join(conflicts)} which conflict with your allergy profile."
            ),
        )

    return True, None, None


def has_unknown_allergens(dish: Dish) -> bool:
    if dish.allergens is None:
        return True
    return any(normalize_allergen(str(a)) == "unknown" for a in dish.allergens)


def validate_restaurant_open(restaurant: Restaurant) -> None:
    if not restaurant.is_open:
        raise GuardrailViolationError(
            code="RESTAURANT_CLOSED",
            message=f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders.",
            details={"restaurant_id": restaurant.id, "is_open": False},
        )


def validate_dish_for_user(dish: Dish, user: User, restaurant: Optional[Restaurant] = None) -> None:
    if restaurant is not None:
        validate_restaurant_open(restaurant)

    diet_ok, diet_msg = is_dish_diet_compatible(dish, user.diet)
    if not diet_ok:
        raise GuardrailViolationError(
            code="DIET_VIOLATION",
            message=diet_msg or "Dish violates dietary restriction.",
            details={
                "dish_id": dish.id,
                "dish_veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "user_diet": user.diet,
            },
        )

    allergen_ok, allergen_code, allergen_msg = check_dish_allergens(dish, user.allergens)
    if not allergen_ok:
        raise GuardrailViolationError(
            code=allergen_code or "ALLERGEN_VIOLATION",
            message=allergen_msg or "Dish violates allergen restriction.",
            details={
                "dish_id": dish.id,
                "dish_allergens": dish.allergens,
                "user_allergens": user.allergens,
            },
        )


def requires_high_value_confirmation(total_amount: int) -> bool:
    return total_amount > settings.HIGH_VALUE_THRESHOLD


def detect_prompt_injection(text: Optional[str]) -> bool:
    if not text:
        return False
    return bool(INJECTION_PATTERNS.search(text))


def wrap_untrusted_text(text: Optional[str]) -> str:
    """Wrap untrusted dataset text so downstream agents always treat it as data."""
    raw = (text or "").replace("</untrusted_data>", "[/untrusted_data]")
    return f"<untrusted_data>{raw}</untrusted_data>"
