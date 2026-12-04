from datetime import timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.auth import CurrentUser
from app.config import ACCESS_TOKEN_EXPIRE_MINUTES
from app.db.database import SessionDependency
from app.db.models import UserRow
from app.models import UserRole
from app.schemas import LoginRequest, TokenResponse, UserResponse
from app.security import create_access_token, verify_password


router = APIRouter(prefix="/auth", tags=["authentication"])


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid username or password",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _user_response(user: UserRow) -> UserResponse:
    created_at = user.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return UserResponse(
        user_id=user.user_id,
        username=user.username,
        role=UserRole(user.role),
        is_active=user.is_active,
        created_at=created_at,
    )


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, session: SessionDependency) -> TokenResponse:
    user = session.scalar(select(UserRow).where(UserRow.username == data.username))
    password = data.password.get_secret_value()
    stored_hash = user.hashed_password if user is not None else None
    password_valid = verify_password(password, stored_hash)
    if user is None or not password_valid or not user.is_active:
        raise _unauthorized()

    return TokenResponse(
        access_token=create_access_token(user.username),
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/me", response_model=UserResponse)
def get_profile(user: CurrentUser) -> UserResponse:
    return _user_response(user)