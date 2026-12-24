from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.services.guardrails import normalize_allergens, normalize_diet

DietLiteral = Literal["veg", "jain", "eggetarian", "nonveg"]


class SignupRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    address: str = Field(default="", max_length=500)
    city: str = Field(..., min_length=1, max_length=100)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    diet: DietLiteral = "veg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: Optional[int] = Field(default=None, gt=0)

    @field_validator("diet", mode="before")
    @classmethod
    def _val_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens", mode="before")
    @classmethod
    def _val_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class EvalTokenRequest(BaseModel):
    diet: DietLiteral = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(..., min_length=1, max_length=100)
    budget: Optional[int] = Field(default=None, gt=0)
    address: Optional[str] = Field(default=None, max_length=500)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)

    @field_validator("diet", mode="before")
    @classmethod
    def _val_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens", mode="before")
    @classmethod
    def _val_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


class EvalTokenResponse(BaseModel):
    token: str


class UserProfileResponse(BaseModel):
    id: str
    name: str
    email: str
    address: str
    city: str
    lat: Optional[float] = None
    lng: Optional[float] = None
    diet: DietLiteral
    allergens: list[str]
    default_budget: Optional[int] = None
    is_eval_user: bool = False


class UpdateProfileRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    address: Optional[str] = Field(default=None, max_length=500)
    city: Optional[str] = Field(default=None, min_length=1, max_length=100)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    diet: Optional[DietLiteral] = None
    allergens: Optional[list[str]] = None
    default_budget: Optional[int] = Field(default=None, gt=0)

    @field_validator("diet", mode="before")
    @classmethod
    def _val_diet(cls, v: Optional[str]) -> Optional[str]:
        return normalize_diet(v) if v is not None else None

    @field_validator("allergens", mode="before")
    @classmethod
    def _val_allergens(cls, v: Optional[list[str]]) -> Optional[list[str]]:
        return normalize_allergens(v) if v is not None else None


class AuthResponse(BaseModel):
    token: str
    user: UserProfileResponse
