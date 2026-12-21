from typing import Union

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.admin import Admin
from app.models.user import User
from app.schemas.auth import (
    AdminPublic,
    ForgotPasswordOtpRequest,
    ForgotPasswordOtpResponse,
    ForgotPasswordResetRequest,
    ForgotPasswordResetResponse,
    ProfileUpdateRequest,
    RegisterResponse,
    TokenResponse,
    UserLoginRequest,
    UserPublic,
    UserRegisterRequest,
)
from app.services.auth_service import (
    authenticate_user,
    register_user,
    request_password_reset_otp,
    send_registration_confirmation_if_configured,
    update_user_profile,
    verify_otp_and_reset_password,
)
from app.services.security import (
    AuthenticatedPrincipal,
    get_current_principal,
    get_current_user,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new traveler account",
)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)) -> RegisterResponse:
    user = register_user(db, payload)
    send_registration_confirmation_if_configured(user)
    return RegisterResponse(
        message="Account created successfully. Please sign in to continue.",
        user=UserPublic.model_validate(user),
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate a traveler user",
)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return authenticate_user(db, payload)


@router.get(
    "/me",
    response_model=Union[UserPublic, AdminPublic],
    status_code=status.HTTP_200_OK,
    summary="Get the currently authenticated account profile",
)
def get_me(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> Union[UserPublic, AdminPublic]:
    if principal.role == "admin" and isinstance(principal.account, Admin):
        return AdminPublic.model_validate(principal.account)
    return UserPublic.model_validate(principal.account)


@router.put(
    "/profile",
    response_model=UserPublic,
    status_code=status.HTTP_200_OK,
    summary="Update authenticated traveler profile",
)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPublic:
    updated = update_user_profile(db, current_user, payload)
    return UserPublic.model_validate(updated)


@router.post(
    "/forgot-password/send-otp",
    response_model=ForgotPasswordOtpResponse,
    status_code=status.HTTP_200_OK,
    summary="Send a 6-digit password reset OTP via SMTP email",
)
def send_forgot_password_otp(
    payload: ForgotPasswordOtpRequest,
    db: Session = Depends(get_db),
) -> ForgotPasswordOtpResponse:
    return request_password_reset_otp(db, payload)


@router.post(
    "/forgot-password/reset",
    response_model=ForgotPasswordResetResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify OTP and reset traveler password",
)
def reset_password_with_otp(
    payload: ForgotPasswordResetRequest,
    db: Session = Depends(get_db),
) -> ForgotPasswordResetResponse:
    return verify_otp_and_reset_password(db, payload)
