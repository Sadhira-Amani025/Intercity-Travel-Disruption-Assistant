from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.auth import _validate_indian_mobile_number, _validate_password_strength


class AdminSystemMetrics(BaseModel):
    total_users: int
    total_admins: int
    total_searches: int
    total_alternative_routes: int
    total_recovery_plans: int
    recovered_plans_count: int
    total_trips: int
    active_disruptions: int
    total_disruptions: int
    total_schedules: int
    total_chat_sessions: int
    total_chat_messages: int
    total_otp_requests: int
    smtp_configured: bool
    smtp_host: str
    smtp_sender: str


class AdminMonitoredUser(BaseModel):
    id: int
    full_name: str
    email: str
    mobile_number: str
    created_at: datetime
    searches_count: int
    recovery_plans_count: int
    recovered_count: int
    trips_count: int
    chat_sessions_count: int


class AdminMonitoredSearch(BaseModel):
    id: int
    user_id: int
    user_name: str
    user_email: str
    source: str
    destination: str
    journey_date: str
    disruption_status: str
    selected_transport_modes: str
    delay_minutes: int
    routes_count: int
    created_at: datetime


class AdminMonitoredPlan(BaseModel):
    id: int
    user_id: int
    user_name: str
    user_email: str
    source: str
    destination: str
    recommended_mode: str
    operator_name: str
    departure_time: str
    arrival_time: str
    duration_minutes: int
    estimated_cost: float
    status: str
    created_at: datetime


class AdminMonitoredDisruption(BaseModel):
    id: int
    user_id: int
    user_name: str
    trip_id: int
    source: Optional[str] = None
    destination: Optional[str] = None
    disruption_type: str
    severity: str
    delay_minutes: int
    status: str
    description: Optional[str] = None
    created_at: datetime


class AdminMonitoredOtp(BaseModel):
    id: int
    email: str
    attempts: int
    is_used: bool
    expires_at: datetime
    created_at: datetime


class AdminMonitoringResponse(BaseModel):
    metrics: AdminSystemMetrics
    users: list[AdminMonitoredUser]
    recent_searches: list[AdminMonitoredSearch]
    recovery_plans: list[AdminMonitoredPlan]
    disruptions: list[AdminMonitoredDisruption]
    otp_audit: list[AdminMonitoredOtp]


class AdminSmtpTestResponse(BaseModel):
    status: str
    message: str
    recipient: str


class AdminUserActionResponse(BaseModel):
    message: str
    user_id: int


class AdminUserCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    mobile_number: str = Field(..., min_length=10, max_length=20)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile_number(cls, value: str) -> str:
        return _validate_indian_mobile_number(value)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return _validate_password_strength(value)


class AdminUserPasswordResetRequest(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return _validate_password_strength(value)


class AdminUserTripSummary(BaseModel):
    id: int
    source_city: str
    destination_city: str
    travel_date: str
    transport_type: str
    passenger_count: int
    budget: float
    created_at: datetime


class AdminUserDetailResponse(BaseModel):
    user: AdminMonitoredUser
    searches: list[AdminMonitoredSearch]
    recovery_plans: list[AdminMonitoredPlan]
    trips: list[AdminUserTripSummary]
    disruptions: list[AdminMonitoredDisruption]

