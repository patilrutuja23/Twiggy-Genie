import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    SignupRequest,
    UpdateProfileRequest,
    UserProfileResponse,
)
from app.security.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(tags=["auth"])


def _to_profile(user: User) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        address=user.address,
        city=user.city,
        lat=user.lat,
        lng=user.lng,
        diet=user.diet,  # type: ignore[arg-type]
        allergens=list(user.allergens or []),
        default_budget=user.default_budget,
        is_eval_user=user.is_eval_user,
    )


@router.post("/api/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email_norm = payload.email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        id=f"usr_{uuid.uuid4().hex[:20]}",
        name=payload.name.strip(),
        email=email_norm,
        password_hash=hash_password(payload.password),
        address=payload.address.strip() or f"{payload.city.strip()}, India",
        city=payload.city.strip(),
        lat=payload.lat,
        lng=payload.lng,
        diet=payload.diet,
        allergens=list(payload.allergens),
        default_budget=payload.default_budget,
        is_eval_user=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return AuthResponse(token=create_access_token(user), user=_to_profile(user))


@router.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email_norm = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email_norm).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    return AuthResponse(token=create_access_token(user), user=_to_profile(user))


@router.get("/api/auth/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    return _to_profile(current_user)


@router.put("/api/auth/me", response_model=UserProfileResponse)
def update_me(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.address is not None:
        current_user.address = payload.address.strip()
    if payload.city is not None:
        current_user.city = payload.city.strip()
    if payload.lat is not None:
        current_user.lat = payload.lat
    if payload.lng is not None:
        current_user.lng = payload.lng
    if payload.diet is not None:
        current_user.diet = payload.diet
    if payload.allergens is not None:
        current_user.allergens = list(payload.allergens)
    if payload.default_budget is not None:
        current_user.default_budget = payload.default_budget

    db.commit()
    db.refresh(current_user)
    return _to_profile(current_user)


@router.post("/api/eval/token", response_model=EvalTokenResponse)
def create_eval_token(
    payload: EvalTokenRequest, db: Session = Depends(get_db)
) -> EvalTokenResponse:
    """Required evaluator endpoint.

    Creates a brand-new isolated user on every request and returns a valid JWT
    usable as the Bearer token for both the Commerce API and the /mcp server.
    """
    uid = f"eval_{uuid.uuid4().hex[:20]}"
    random_pw = secrets.token_urlsafe(24)
    city = payload.city.strip()
    user = User(
        id=uid,
        name=f"Eval User {uid[-6:]}",
        email=f"{uid}@eval.twiggygenie.local",
        password_hash=hash_password(random_pw),
        address=(payload.address or f"City Center, {city}").strip(),
        city=city,
        lat=payload.lat,
        lng=payload.lng,
        diet=payload.diet,
        allergens=list(payload.allergens),
        default_budget=payload.budget,
        is_eval_user=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user)
    return EvalTokenResponse(token=token)
