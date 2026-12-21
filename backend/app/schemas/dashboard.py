from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

TransportType = Literal["Train", "Bus", "Flight"]
TripStatus = Literal["Scheduled", "Disrupted", "Recovered", "Completed", "Cancelled"]
DisruptionType = Literal[
    "Major Delay",
    "Cancellation",
    "Route Change",
    "Missed Connection",
    "Delay",
    "Missed connection",
    "Route suspension",
]
SeverityType = Literal["Low", "Medium", "High"]
DisruptionStatus = Literal["Active", "Resolved"]
RecoveryPlanStatus = Literal["Saved", "Applied", "Archived"]


class DashboardOverviewResponse(BaseModel):
    total_trips: int
    upcoming_journeys: int
    active_disruptions: int
    recovery_plans: int


class TripCreateRequest(BaseModel):
    source: str = Field(..., min_length=2, max_length=120)
    destination: str = Field(..., min_length=2, max_length=120)
    travel_datetime: datetime
    transport_type: TransportType
    passenger_count: int = Field(..., ge=1, le=20)
    budget: float = Field(..., ge=0, le=1000000)
    carrier_name: Optional[str] = Field(default=None, max_length=100)
    notes: Optional[str] = Field(default=None, max_length=400)

    @field_validator("source", "destination")
    @classmethod
    def clean_city(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Location must be at least 2 characters.")
        return cleaned

    @field_validator("carrier_name", "notes")
    @classmethod
    def clean_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class TripUpdateRequest(BaseModel):
    source: Optional[str] = Field(default=None, min_length=2, max_length=120)
    destination: Optional[str] = Field(default=None, min_length=2, max_length=120)
    travel_datetime: Optional[datetime] = None
    transport_type: Optional[TransportType] = None
    passenger_count: Optional[int] = Field(default=None, ge=1, le=20)
    budget: Optional[float] = Field(default=None, ge=0, le=1000000)
    carrier_name: Optional[str] = Field(default=None, max_length=100)
    status: Optional[TripStatus] = None
    notes: Optional[str] = Field(default=None, max_length=400)


class TripResponse(BaseModel):
    id: int
    user_id: int
    source: str
    destination: str
    travel_datetime: datetime
    transport_type: str
    passenger_count: int
    budget: float
    carrier_name: Optional[str]
    status: str
    notes: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DisruptionCreateRequest(BaseModel):
    trip_id: int = Field(..., ge=1)
    disruption_type: DisruptionType
    severity: SeverityType = "Medium"
    delay_minutes: Optional[int] = Field(default=None, ge=0, le=2880)
    description: Optional[str] = Field(default="", max_length=600)

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: Optional[str]) -> str:
        if not value:
            return ""
        return " ".join(value.strip().split())


class DisruptionUpdateRequest(BaseModel):
    status: DisruptionStatus


class DisruptionResponse(BaseModel):
    id: int
    user_id: int
    trip_id: int
    disruption_type: str
    severity: str
    delay_minutes: Optional[int]
    description: str
    status: str
    created_at: datetime
    trip_source: str
    trip_destination: str
    trip_transport_type: str
    trip_travel_datetime: datetime
    trip_passenger_count: int = 1
    trip_budget: float = 100.0


class AnalyzeDisruptionRequest(BaseModel):
    disruption_id: int = Field(..., ge=1)


class BookingLinkSchema(BaseModel):
    provider: str
    mode: str
    url: str


class RouteLegSchema(BaseModel):
    mode: str
    operator_name: str
    service_number: str
    origin_city: str
    destination_city: str
    stops: Optional[str] = None
    departure_time: str
    arrival_time: str
    duration_minutes: int
    fare_per_passenger: float
    service_status: str
    booking_url: str


class RecoveryOptionSchema(BaseModel):
    recommended_mode: str
    transport_combination: str
    operator_name: str
    route_summary: str
    departure_time: str
    arrival_time: str
    duration_minutes: int
    estimated_cost: float
    per_passenger_cost: float
    within_budget: bool
    transfer_locations: str
    connection_waiting_minutes: int
    comfort_score: int
    feasibility_score: int
    is_feasible: bool
    ranking_category: str
    ranking_tags: list[str]
    availability_status: str
    ai_rationale: str
    data_source_label: str
    legs: list[RouteLegSchema]
    booking_links: list[BookingLinkSchema]


class RejectedAlternativeSchema(BaseModel):
    mode: str
    operator_name: str
    route_summary: str
    departure_time: str
    reason: str
    data_source_label: str


class RecoveryAnalysisResponse(BaseModel):
    disruption_id: int
    trip_id: int
    source: str
    destination: str
    original_mode: str
    passenger_count: int
    budget: float
    disruption_type: str
    analysis_summary: str
    data_disclaimer: str
    options: list[RecoveryOptionSchema]
    rejected_alternatives: list[RejectedAlternativeSchema]


class RecoveryPlanCreateRequest(BaseModel):
    trip_id: int = Field(..., ge=1)
    disruption_id: Optional[int] = Field(default=None, ge=1)
    recommended_mode: str = Field(..., min_length=2, max_length=40)
    transport_combination: Optional[str] = Field(default=None, max_length=80)
    operator_name: str = Field(..., min_length=2, max_length=160)
    route_summary: str = Field(..., min_length=3, max_length=300)
    departure_time: str = Field(..., min_length=2, max_length=60)
    arrival_time: str = Field(..., min_length=2, max_length=60)
    duration_minutes: int = Field(..., ge=1)
    estimated_cost: float = Field(..., ge=0)
    transfer_locations: Optional[str] = Field(default="Direct (No transfer)", max_length=240)
    connection_waiting_minutes: int = Field(default=0, ge=0)
    ranking_category: Optional[str] = Field(default=None, max_length=60)
    availability_status: Optional[str] = Field(
        default="Unverified — Sample Schedule (Check official booking site)",
        max_length=180,
    )
    booking_links: list[BookingLinkSchema] = Field(default_factory=list)
    legs: list[RouteLegSchema] = Field(default_factory=list)
    feasibility_score: int = Field(..., ge=0, le=100)
    ai_rationale: str = Field(..., min_length=5, max_length=600)
    data_source_label: str = Field(
        default="Sample Transport Dataset (Simulated Schedule)",
        max_length=160,
    )


class RecoveryPlanUpdateRequest(BaseModel):
    status: RecoveryPlanStatus


class QuickSaveRouteRequest(BaseModel):
    source: str = Field(..., min_length=2, max_length=120)
    destination: str = Field(..., min_length=2, max_length=120)
    journey_date: str = Field(..., min_length=8, max_length=20)
    scheduled_departure: str = Field(default="08:00", max_length=16)
    recommended_mode: str = Field(..., min_length=2, max_length=40)
    transport_combination: Optional[str] = Field(default=None, max_length=80)
    operator_name: str = Field(..., min_length=2, max_length=160)
    route_summary: str = Field(..., min_length=2, max_length=300)
    departure_time: str = Field(..., min_length=1, max_length=60)
    arrival_time: str = Field(..., min_length=1, max_length=60)
    duration_minutes: int = Field(default=60, ge=1)
    estimated_cost: float = Field(default=0.0, ge=0)
    transfer_locations: Optional[str] = Field(default="Direct (No transfer)", max_length=240)
    connection_waiting_minutes: int = Field(default=0, ge=0)
    ranking_category: Optional[str] = Field(default=None, max_length=60)
    availability_status: Optional[str] = Field(
        default="Check on Official Booking Website",
        max_length=180,
    )
    booking_links: list[BookingLinkSchema] = Field(default_factory=list)
    legs: list[dict[str, Any]] = Field(default_factory=list)
    feasibility_score: int = Field(default=80, ge=0, le=100)
    ai_rationale: str = Field(default="Saved from Smart Journey Recovery Results.", max_length=600)
    data_source_label: str = Field(default="Live Web Search", max_length=160)


class OriginalTripContextSchema(BaseModel):
    id: int
    source: str
    destination: str
    travel_datetime: datetime
    transport_type: str
    passenger_count: int
    budget: float
    carrier_name: Optional[str]
    status: str


class DisruptionContextSchema(BaseModel):
    id: int
    disruption_type: str
    severity: str
    delay_minutes: Optional[int]
    description: str
    status: str


class RecoveryPlanResponse(BaseModel):
    id: int
    user_id: int
    trip_id: int
    disruption_id: Optional[int]
    source: str
    destination: str
    recommended_mode: str
    transport_combination: Optional[str]
    operator_name: str
    route_summary: str
    departure_time: str
    arrival_time: str
    duration_minutes: int
    estimated_cost: float
    transfer_locations: Optional[str]
    connection_waiting_minutes: int
    ranking_category: Optional[str]
    availability_status: Optional[str]
    booking_links: list[BookingLinkSchema] = Field(default_factory=list)
    legs: list[RouteLegSchema] = Field(default_factory=list)
    feasibility_score: int
    ai_rationale: str
    data_source_label: str
    status: str
    created_at: datetime
    original_trip: Optional[OriginalTripContextSchema] = None
    disruption_info: Optional[DisruptionContextSchema] = None

    model_config = ConfigDict(from_attributes=True)


class DisruptionAlertResponse(BaseModel):
    id: str
    title: str
    message: str
    transport_type: str
    severity: str
    corridor: str
    source_label: str
    is_sample_data: bool
    created_at: datetime


class ChatHistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)


class RecoveryChatRequest(BaseModel):
    disruption_id: int = Field(..., ge=1)
    message: str = Field(..., min_length=1, max_length=1200)
    history: list[ChatHistoryTurn] = Field(default_factory=list)


class RecoveryChatResponse(BaseModel):
    reply: str
    disruption_id: int
    trip_id: int
    referenced_options: list[str]
    data_disclaimer: str
