import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.admin import Admin
from app.models.password_reset_otp import PasswordResetOtp
from app.models.user import User
from app.schemas.auth import (
    AdminLoginRequest,
    AdminPublic,
    ForgotPasswordOtpRequest,
    ForgotPasswordOtpResponse,
    ForgotPasswordResetRequest,
    ForgotPasswordResetResponse,
    ProfileUpdateRequest,
    TokenResponse,
    UserLoginRequest,
    UserPublic,
    UserRegisterRequest,
)
from app.services.email_service import (
    SmtpConfigurationError,
    SmtpDeliveryError,
    is_smtp_configured,
    send_email,
    send_password_reset_otp_email,
)
from app.services.security import create_access_token, hash_password, verify_password

settings = get_settings()
logger = logging.getLogger(__name__)


def _hash_otp(email: str, otp_code: str) -> str:
    payload = f"{email}:{otp_code}:{settings.JWT_SECRET_KEY}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _normalize_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def register_user(db: Session, payload: UserRegisterRequest) -> User:
    """Create a new passenger user after enforcing email uniqueness."""
    existing_user = db.query(User).filter(User.email == payload.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address is already registered.",
        )

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        mobile_number=payload.mobile_number,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, payload: UserLoginRequest) -> TokenResponse:
    """Verify passenger credentials and issue a signed JWT access token."""
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email address or password.",
        )

    ttl = (
        timedelta(days=settings.REMEMBER_ME_EXPIRE_DAYS)
        if payload.remember_me
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    token, expires_in = create_access_token(subject=str(user.id), role="user", expires_delta=ttl)

    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        role="user",
        user=UserPublic.model_validate(user),
    )


def authenticate_admin(db: Session, payload: AdminLoginRequest) -> TokenResponse:
    """Verify administrator credentials (email or username) and issue an admin JWT."""
    admin = (
        db.query(Admin)
        .filter(
            or_(
                Admin.email == payload.identifier,
                Admin.username == payload.identifier,
            )
        )
        .first()
    )
    if not admin or not verify_password(payload.password, admin.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator credentials.",
        )

    ttl = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    token, expires_in = create_access_token(subject=str(admin.id), role="admin", expires_delta=ttl)

    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        role="admin",
        user=AdminPublic.model_validate(admin),
    )


def update_user_profile(db: Session, user: User, payload: ProfileUpdateRequest) -> User:
    """Update authenticated traveler profile details while enforcing email uniqueness."""
    if payload.email != user.email:
        conflict = (
            db.query(User)
            .filter(User.email == payload.email, User.id != user.id)
            .first()
        )
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Another account already uses this email address.",
            )

    user.full_name = payload.full_name
    user.email = payload.email
    user.mobile_number = payload.mobile_number
    db.commit()
    db.refresh(user)
    return user


def send_registration_confirmation_if_configured(user: User) -> None:
    """Send an optional welcome email via SMTP after traveler registration when configured."""
    if not is_smtp_configured():
        return
    try:
        send_email(
            recipient_email=user.email,
            subject="Welcome to TravelAssist",
            text_body=(
                f"Hello {user.full_name},\n\n"
                "Your TravelAssist traveler account has been created successfully.\n"
                "You can sign in anytime to search multi-modal recovery routes during train delays or cancellations.\n\n"
                "— TravelAssist"
            ),
        )
    except (SmtpConfigurationError, SmtpDeliveryError) as exc:
        logger.warning("Optional registration confirmation email skipped for %s: %s", user.email, exc)


def request_password_reset_otp(
    db: Session,
    payload: ForgotPasswordOtpRequest,
) -> ForgotPasswordOtpResponse:
    """Generate a single-use 6-digit OTP and email it to the traveler via SMTP."""
    active_settings = get_settings()
    if not is_smtp_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "SMTP email service is not configured. Please set SMTP_HOST, SMTP_USER, and SMTP_PASSWORD "
                "in backend/.env before sending password reset OTP emails."
            ),
        )

    user = db.query(User).filter(User.email == payload.email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No traveler account is registered with this email address.",
        )

    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    expire_minutes = max(1, active_settings.OTP_EXPIRE_MINUTES)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=expire_minutes)

    # Invalidate earlier unused OTPs for this account before issuing a fresh one
    (
        db.query(PasswordResetOtp)
        .filter(PasswordResetOtp.user_id == user.id, PasswordResetOtp.is_used.is_(False))
        .update({"is_used": True})
    )

    otp_record = PasswordResetOtp(
        user_id=user.id,
        email=user.email,
        otp_hash=_hash_otp(user.email, otp_code),
        expires_at=expires_at,
        attempts=0,
        is_used=False,
    )
    db.add(otp_record)
    db.flush()

    try:
        send_password_reset_otp_email(
            recipient_email=user.email,
            recipient_name=user.full_name,
            otp_code=otp_code,
            expire_minutes=expire_minutes,
        )
    except (SmtpConfigurationError, SmtpDeliveryError) as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    db.commit()
    return ForgotPasswordOtpResponse(
        message=f"A 6-digit verification OTP has been sent to {user.email}.",
        email=user.email,
        expires_in_minutes=expire_minutes,
        smtp_configured=True,
    )


def verify_otp_and_reset_password(
    db: Session,
    payload: ForgotPasswordResetRequest,
) -> ForgotPasswordResetResponse:
    """Verify a valid 6-digit OTP and update the traveler's password."""
    active_settings = get_settings()
    record = (
        db.query(PasswordResetOtp)
        .filter(
            PasswordResetOtp.email == payload.email,
            PasswordResetOtp.is_used.is_(False),
        )
        .order_by(PasswordResetOtp.id.desc())
        .first()
    )

    if not record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active OTP found for this email. Please request a new OTP.",
        )

    now = datetime.now(timezone.utc)
    if now > _normalize_utc(record.expires_at):
        record.is_used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This OTP has expired. Please request a new verification code.",
        )

    max_attempts = max(1, active_settings.OTP_MAX_ATTEMPTS)
    if record.attempts >= max_attempts:
        record.is_used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP verification attempts exceeded. Please request a new OTP.",
        )

    expected_hash = _hash_otp(payload.email, payload.otp)
    if not hmac.compare_digest(expected_hash, record.otp_hash):
        record.attempts += 1
        remaining = max_attempts - record.attempts
        if remaining <= 0:
            record.is_used = True
        db.commit()
        detail = (
            f"Invalid OTP code. {remaining} attempt(s) remaining."
            if remaining > 0
            else "Invalid OTP code. Maximum attempts exceeded; please request a new OTP."
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)

    user = db.query(User).filter(User.id == record.user_id).first()
    if not user:
        record.is_used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated traveler account could not be found.",
        )

    user.hashed_password = hash_password(payload.new_password)
    record.is_used = True
    db.commit()
    return ForgotPasswordResetResponse(
        message="Password reset successfully. You can now sign in with your new password."
    )
