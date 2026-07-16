from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import (
    CurrentUser, create_access_token, hash_password, verify_password,
)
from app.models.user import User
from app.schemas.auth import (
    LoginRequest, LoginResponse, OKResponse, RegisterRequest,
)
from app.services.audit import log_action
from datetime import datetime, timezone

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """Register a new user. GDPR consent required."""
    from sqlalchemy import select
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        gdpr_consent_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await db.flush()
    token = create_access_token(user.id, user.role.value)
    await log_action(db, user_id=user.id, action="user.register")
    return LoginResponse(access_token=token, user_id=user.id, role=user.role.value)


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account deactivated")
    token = create_access_token(user.id, user.role.value)
    await log_action(db, user_id=user.id, action="user.login")
    return LoginResponse(access_token=token, user_id=user.id, role=user.role.value)


@router.get("/me")
async def get_me(current_user: CurrentUser):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "preferences": current_user.preferences,
        "notification_channels": current_user.notification_channels,
    }


@router.post("/logout", response_model=OKResponse)
async def logout(current_user: CurrentUser, db: AsyncSession = Depends(get_db)):
    await log_action(db, user_id=current_user.id, action="user.logout")
    return OKResponse(message="Logged out")
