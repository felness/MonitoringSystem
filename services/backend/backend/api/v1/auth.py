import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.dependencies import get_current_user, get_db
from backend.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from backend.repositories.user import UserRepository
from backend.schemas.auth import (
    LoginRequest,
    MessageResponse,
    RefreshRequest,
    RegisterIndividualRequest,
    RegisterLegalEntityRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserResponse,
)
from backend.services.email import send_verification_email
from shared.db.models import AppUser

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register/individual", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_individual(
    body: RegisterIndividualRequest,
    db: AsyncSession = Depends(get_db),
):
    repo = UserRepository(db)
    existing = await repo.get_by_email(body.email)
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    token = secrets.token_urlsafe(32)
    user = await repo.create(
        email=body.email,
        password_hash=hash_password(body.password),
        account_type="individual",
        first_name=body.first_name,
        last_name=body.last_name,
        patronymic=body.patronymic,
        phone=body.phone,
        email_verification_token=token,
        email_verification_sent_at=datetime.now(timezone.utc),
    )
    send_verification_email(user.email, token)
    return user


@router.post("/register/legal-entity", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_legal_entity(
    body: RegisterLegalEntityRequest,
    db: AsyncSession = Depends(get_db),
):
    repo = UserRepository(db)
    existing = await repo.get_by_email(body.email)
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    token = secrets.token_urlsafe(32)
    user = await repo.create(
        email=body.email,
        password_hash=hash_password(body.password),
        account_type="legal_entity",
        company_name=body.company_name,
        inn=body.inn,
        ogrn=body.ogrn,
        kpp=body.kpp,
        legal_address=body.legal_address,
        contact_person=body.contact_person,
        position=body.position,
        phone=body.phone,
        email_verification_token=token,
        email_verification_sent_at=datetime.now(timezone.utc),
    )
    send_verification_email(user.email, token)
    return user


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    repo = UserRepository(db)
    user = await repo.get_by_email(body.email)

    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account deactivated")

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, db: AsyncSession = Depends(get_db)):
    payload = decode_token(body.refresh_token)
    if payload is None or payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    user_id = int(payload["sub"])
    repo = UserRepository(db)
    user = await repo.get_by_id(user_id)

    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(token: str, db: AsyncSession = Depends(get_db)):
    repo = UserRepository(db)
    user = await repo.get_by_verification_token(token)

    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification token")

    if user.is_email_verified:
        return MessageResponse(message="Email already verified")

    await repo.update_user(user.id, is_email_verified=True, email_verification_token=None)
    return MessageResponse(message="Email verified successfully")


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: AppUser = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserResponse)
async def update_me(
    body: UpdateProfileRequest,
    current_user: AppUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    repo = UserRepository(db)
    update_data = body.model_dump(exclude_unset=True)
    if not update_data:
        return current_user

    update_data["updated_at"] = datetime.now(timezone.utc)
    user = await repo.update_user(current_user.id, **update_data)
    return user


@router.post("/resend-verification", response_model=MessageResponse)
async def resend_verification(current_user: AppUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if current_user.is_email_verified:
        return MessageResponse(message="Email already verified")

    repo = UserRepository(db)
    token = secrets.token_urlsafe(32)
    await repo.update_user(
        current_user.id,
        email_verification_token=token,
        email_verification_sent_at=datetime.now(timezone.utc),
    )
    send_verification_email(current_user.email, token)
    return MessageResponse(message="Verification email sent")
