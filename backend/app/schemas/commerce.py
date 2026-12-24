from typing import Optional

from pydantic import BaseModel, Field


class AddToCartRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=32)
    quantity: int = Field(default=1, ge=1, le=100)
    replace_cart: bool = False


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=100)


class UpdateCartAddressRequest(BaseModel):
    delivery_address: str = Field(..., min_length=1, max_length=500)
    delivery_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    delivery_lng: Optional[float] = Field(default=None, ge=-180, le=180)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=1, max_length=128)
    high_value_confirmed: bool = False


class CancelOrderRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=300)


class AdvanceOrderStatusRequest(BaseModel):
    target_status: Optional[str] = Field(default=None, max_length=32)


class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=4000)


class ChatStreamRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    history: list[ChatMessage] = Field(default_factory=list)
    confirmation_id: Optional[str] = None
    high_value_confirmed: bool = False
