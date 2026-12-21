from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

ScheduleMode = Literal["Train", "Bus", "Flight"]
ServiceStatus = Literal["On Time", "Delayed", "Cancelled", "Route Change", "Suspended", "Limited"]


class TransportScheduleCreateRequest(BaseModel):
    mode: ScheduleMode
    operator_name: str = Field(..., min_length=2, max_length=120)
    service_number: str = Field(..., min_length=1, max_length=60)
    origin_city: str = Field(..., min_length=2, max_length=120)
    destination_city: str = Field(..., min_length=2, max_length=120)
    stops: Optional[str] = Field(default=None, max_length=400)
    departure_time: str = Field(..., min_length=4, max_length=16)
    arrival_time: str = Field(..., min_length=4, max_length=16)
    duration_minutes: int = Field(..., ge=5, le=2880)
    fare: float = Field(..., ge=0)
    service_status: ServiceStatus = "On Time"
    comfort_score: int = Field(default=75, ge=1, le=100)
    availability_note: str = Field(
        default="Unverified — Sample Schedule (Check official booking site)",
        max_length=180,
    )
    booking_url: str = Field(..., min_length=8, max_length=300)
    data_source: str = Field(default="Sample Transport Dataset", max_length=100)
    is_sample_data: bool = True

    @field_validator("origin_city", "destination_city", "operator_name", "service_number")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return " ".join(value.strip().split())

    @field_validator("booking_url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
            raise ValueError("Booking URL must start with http:// or https://")
        return cleaned


class TransportScheduleUpdateRequest(BaseModel):
    mode: Optional[ScheduleMode] = None
    operator_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    service_number: Optional[str] = Field(default=None, min_length=1, max_length=60)
    origin_city: Optional[str] = Field(default=None, min_length=2, max_length=120)
    destination_city: Optional[str] = Field(default=None, min_length=2, max_length=120)
    stops: Optional[str] = Field(default=None, max_length=400)
    departure_time: Optional[str] = Field(default=None, min_length=4, max_length=16)
    arrival_time: Optional[str] = Field(default=None, min_length=4, max_length=16)
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=2880)
    fare: Optional[float] = Field(default=None, ge=0)
    service_status: Optional[ServiceStatus] = None
    comfort_score: Optional[int] = Field(default=None, ge=1, le=100)
    availability_note: Optional[str] = Field(default=None, max_length=180)
    booking_url: Optional[str] = Field(default=None, min_length=8, max_length=300)


class TransportScheduleResponse(BaseModel):
    id: int
    mode: str
    operator_name: str
    service_number: str
    origin_city: str
    destination_city: str
    stops: Optional[str]
    departure_time: str
    arrival_time: str
    duration_minutes: int
    fare: float
    service_status: str
    comfort_score: int
    availability_note: str
    booking_url: str
    data_source: str
    is_sample_data: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CsvUploadSummaryResponse(BaseModel):
    inserted: int
    updated: int
    errors: list[str]
    total_schedules: int


class CsvUploadRequest(BaseModel):
    csv_content: str = Field(..., min_length=10)
