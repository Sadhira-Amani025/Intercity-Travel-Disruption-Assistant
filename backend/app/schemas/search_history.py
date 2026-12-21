from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class AlternativeRouteCreate(BaseModel):
    transport_mode: str = Field(..., min_length=1, max_length=60)
    service_name: str = Field(..., min_length=1, max_length=200)
    source: str = Field(..., min_length=1, max_length=120)
    destination: str = Field(..., min_length=1, max_length=120)
    intermediate_stops: Optional[str] = Field(default=None, max_length=400)
    departure_time: str = Field(..., min_length=1, max_length=60)
    arrival_time: str = Field(..., min_length=1, max_length=60)
    journey_duration: int = Field(..., ge=0)
    estimated_fare: float = Field(..., ge=0)
    number_of_transfers: int = Field(default=0, ge=0)
    availability_status: str = Field(..., min_length=1, max_length=180)
    booking_url: str = Field(..., min_length=1, max_length=300)
    route_category: Optional[str] = Field(default=None, max_length=40)
    service_number: Optional[str] = Field(default=None, max_length=80)
    transfer_details: Optional[str] = Field(default=None, max_length=200)
    booking_links: list[dict[str, str]] = Field(default_factory=list)
    segments: list[dict] = Field(default_factory=list)
    ai_explanation: Optional[str] = Field(default=None, max_length=600)


class DisruptionSearchCreateRequest(BaseModel):
    train_number: str = Field(..., min_length=1, max_length=60)
    train_name: Optional[str] = Field(default=None, max_length=140)
    source: str = Field(..., min_length=2, max_length=120)
    destination: str = Field(..., min_length=2, max_length=120)
    journey_date: str = Field(..., min_length=8, max_length=20)
    disruption_status: str = Field(..., min_length=2, max_length=40)
    selected_transport_modes: list[str] = Field(..., min_length=1)
    scheduled_departure: Optional[str] = Field(default=None, max_length=16)
    expected_departure: Optional[str] = Field(default=None, max_length=16)
    delay_minutes: int = Field(default=0, ge=0)
    max_budget: Optional[float] = Field(default=None, ge=0, le=1000000)
    preferred_departure_time: Optional[str] = Field(default=None, max_length=16)
    max_duration_minutes: Optional[int] = Field(default=None, ge=1, le=2880)
    routes: list[AlternativeRouteCreate] = Field(default_factory=list)


class AlternativeRouteResponse(BaseModel):
    id: int
    search_id: int
    transport_mode: str
    service_name: str
    source: str
    destination: str
    intermediate_stops: Optional[str]
    departure_time: str
    arrival_time: str
    journey_duration: int
    estimated_fare: float
    number_of_transfers: int
    availability_status: str
    booking_url: str
    route_category: Optional[str] = None
    service_number: Optional[str] = None
    transfer_details: Optional[str] = None
    booking_links: list[dict[str, str]] = Field(default_factory=list)
    segments: list[dict] = Field(default_factory=list)
    ai_explanation: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class DisruptionSearchSummaryResponse(BaseModel):
    id: int
    user_id: int
    train_number: str
    train_name: Optional[str]
    source: str
    destination: str
    journey_date: str
    disruption_status: str
    selected_transport_modes: list[str]
    scheduled_departure: Optional[str] = None
    expected_departure: Optional[str] = None
    delay_minutes: int = 0
    max_budget: Optional[float] = None
    preferred_departure_time: Optional[str] = None
    max_duration_minutes: Optional[int] = None
    routes_count: int
    created_at: datetime


class DisruptionSearchDetailResponse(DisruptionSearchSummaryResponse):
    historical_notice: str
    alternative_routes: list[AlternativeRouteResponse]


class SearchAssistantChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1200)
    history: list[dict[str, str]] = Field(default_factory=list)


class SearchAssistantChatResponse(BaseModel):
    reply: str
    search_id: int
    referenced_routes: list[str] = Field(default_factory=list)
    saved_plans_count: int = 0
    recovered_plans_count: int = 0
