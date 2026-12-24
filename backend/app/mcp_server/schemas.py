"""Typed Pydantic output schemas for all 8 Twiggy MCP tools."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class ToolError(BaseModel):
    model_config = ConfigDict(extra="allow")
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class DishSummary(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: Optional[list[str]] = None
    allergens_unknown: bool = False
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: Optional[int] = None
    safe_for_user: bool = True
    safety_note: Optional[str] = None


class RestaurantSummary(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    description_untrusted: str
    contains_suspicious_instructions: bool
    is_untrusted_data: bool = True
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: Optional[float] = None
    distance_source: Optional[str] = None
    travel_minutes: Optional[int] = None
    eta_minutes: Optional[int] = None
    min_eta_minutes: Optional[int] = None
    min_price: Optional[int] = None
    max_price: Optional[int] = None
    matching_dish_count: Optional[int] = None
    sample_dishes: list[DishSummary] = Field(default_factory=list)


class SearchRestaurantsOutput(BaseModel):
    model_config = ConfigDict(extra="allow")
    ok: bool
    user_city: Optional[str] = None
    user_diet: Optional[str] = None
    user_allergens: list[str] = Field(default_factory=list)
    count: int = 0
    restaurants: list[RestaurantSummary] = Field(default_factory=list)
    security_note: Optional[str] = None
    error: Optional[ToolError] = None


class GetMenuOutput(BaseModel):
    model_config = ConfigDict(extra="allow")
    ok: bool
    restaurant: Optional[dict[str, Any]] = None
    total_dishes: int = 0
    dishes: list[DishSummary] = Field(default_factory=list)
    security_note: Optional[str] = None
    error: Optional[ToolError] = None


class CartOutput(BaseModel):
    model_config = ConfigDict(extra="allow")
    ok: bool
    cart: Optional[dict[str, Any]] = None
    error: Optional[ToolError] = None


class PreviewOrderOutput(BaseModel):
    model_config = ConfigDict(extra="allow")
    ok: bool
    preview: Optional[dict[str, Any]] = None
    error: Optional[ToolError] = None


class OrderOutput(BaseModel):
    model_config = ConfigDict(extra="allow")
    ok: bool
    order: Optional[dict[str, Any]] = None
    error: Optional[ToolError] = None
