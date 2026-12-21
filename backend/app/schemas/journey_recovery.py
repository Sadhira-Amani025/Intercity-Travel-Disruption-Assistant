from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

PreferredMode = Literal["Train", "Bus", "Flight"]
TrainStatusInput = Literal["Delayed", "Cancelled", "Missed Connection", "Running Normally"]
RouteCategory = Literal["Direct", "Connecting", "Multi-Modal"]


class BookedTrainJourneyRequest(BaseModel):
    train_number: Optional[str] = Field(default=None, max_length=60)
    train_name: Optional[str] = Field(default=None, max_length=140)
    from_station: str = Field(..., min_length=2, max_length=120)
    to_station: str = Field(..., min_length=2, max_length=120)
    journey_date: str = Field(..., min_length=8, max_length=20)
    scheduled_departure: str = Field(..., min_length=4, max_length=16)
    expected_departure: Optional[str] = Field(default=None, max_length=16)
    scheduled_arrival: Optional[str] = Field(default=None, max_length=16)
    current_status: TrainStatusInput = "Delayed"
    selected_modes: list[PreferredMode] = Field(..., min_length=1)
    max_budget: Optional[float] = Field(default=None, ge=0, le=1000000)
    preferred_departure_time: Optional[str] = Field(default=None, max_length=16)
    max_duration_minutes: Optional[int] = Field(default=None, ge=1, le=2880)
    use_web_search: bool = True

    @field_validator("from_station", "to_station")
    @classmethod
    def clean_required(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator(
        "train_number",
        "train_name",
        "expected_departure",
        "scheduled_arrival",
        "preferred_departure_time",
    )
    @classmethod
    def clean_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None

    @field_validator("selected_modes")
    @classmethod
    def dedupe_modes(cls, modes: list[PreferredMode]) -> list[PreferredMode]:
        seen: list[PreferredMode] = []
        for mode in modes:
            if mode not in seen:
                seen.append(mode)
        if not seen:
            raise ValueError("Select at least one preferred alternative transport mode.")
        return seen


class DisruptionCheckRequest(BaseModel):
    train_number: Optional[str] = Field(default=None, max_length=60)
    train_name: Optional[str] = Field(default=None, max_length=140)
    from_station: str = Field(..., min_length=2, max_length=120)
    to_station: str = Field(..., min_length=2, max_length=120)
    journey_date: str = Field(..., min_length=8, max_length=20)
    scheduled_departure: str = Field(..., min_length=4, max_length=16)
    expected_departure: Optional[str] = Field(default=None, max_length=16)
    scheduled_arrival: Optional[str] = Field(default=None, max_length=16)
    current_status: TrainStatusInput = "Delayed"


class DisruptionDetectionResult(BaseModel):
    train_number: str
    train_name: str
    train_name_auto_retrieved: bool
    train_match_status: str = "User Provided"
    from_station: str
    to_station: str
    journey_date: str
    reported_status: str
    detected_status: str
    is_disrupted: bool
    is_cancelled: bool
    delay_minutes: int
    scheduled_departure_datetime: str
    estimated_departure_datetime: str
    scheduled_arrival_datetime: Optional[str] = None
    estimated_arrival_datetime: Optional[str] = None
    detection_summary: str
    is_live_data: bool = False
    data_source_label: str


class ModeSearchRequest(BaseModel):
    from_station: str = Field(..., min_length=2, max_length=120)
    to_station: str = Field(..., min_length=2, max_length=120)
    journey_date: str = Field(..., min_length=8, max_length=20)
    earliest_departure_datetime: Optional[str] = None
    excluded_service_number: Optional[str] = None
    selected_modes: list[PreferredMode] = Field(default_factory=lambda: ["Train", "Bus", "Flight"])
    max_budget: Optional[float] = Field(default=None, ge=0)
    preferred_departure_time: Optional[str] = None
    max_duration_minutes: Optional[int] = Field(default=None, ge=15)


class RouteSegmentSchema(BaseModel):
    mode: PreferredMode
    service_number: str
    service_name: str
    departure_location: str
    destination_location: str
    departure_datetime: str
    arrival_datetime: str
    duration_minutes: int = Field(default=0, ge=0)
    estimated_fare: float = Field(default=0.0, ge=0)
    intermediate_stops: Optional[str] = None
    service_status: str
    booking_url: str


class AlternativeRouteCardSchema(BaseModel):
    route_id: str
    route_number: int = 1
    route_category: RouteCategory = "Direct"
    transport_mode: str
    transport_modes_used: list[PreferredMode]
    service_number: str = ""
    service_name_or_number: str
    departure_location: str
    destination_location: str
    departure_datetime: str
    arrival_datetime: str
    estimated_arrival_time: str
    total_duration_minutes: int
    estimated_fare: float
    intermediate_stops: str
    transfers_count: int
    transfer_details: str
    connection_wait_minutes: int
    is_combined_route: bool
    is_live_verified: bool
    data_source: str
    availability_status: str
    booking_url: str
    booking_links: list[dict[str, str]]
    rank_score: float
    rank_position: int
    ranking_badges: list[str]
    ai_explanation: str
    segments: list[RouteSegmentSchema]


class ModeSearchResponse(BaseModel):
    searched_modes: list[PreferredMode]
    routes: list[AlternativeRouteCardSchema]
    data_disclaimer: str


class RankRoutesRequest(BaseModel):
    journey: BookedTrainJourneyRequest
    disruption: DisruptionDetectionResult
    routes: list[AlternativeRouteCardSchema]


class RankRoutesResponse(BaseModel):
    ranked_routes: list[AlternativeRouteCardSchema]
    direct_routes: list[AlternativeRouteCardSchema]
    connecting_routes: list[AlternativeRouteCardSchema]
    multimodal_routes: list[AlternativeRouteCardSchema]


class CorridorInfoSchema(BaseModel):
    source_name: str
    destination_name: str
    straight_distance_km: float
    road_distance_km: float
    driving_duration_minutes: int
    data_source: str


class WebSearchResultSchema(BaseModel):
    title: str
    provider: str
    mode: str
    url: str
    snippet: str
    source_type: str


class WebSearchQueryRequest(BaseModel):
    from_station: str = Field(..., min_length=2, max_length=120)
    to_station: str = Field(..., min_length=2, max_length=120)
    journey_date: str = Field(..., min_length=8, max_length=20)
    selected_modes: list[PreferredMode] = Field(..., min_length=1)


class WebSearchQueryResponse(BaseModel):
    searched_modes: list[PreferredMode]
    corridor_info: Optional[CorridorInfoSchema] = None
    results: list[WebSearchResultSchema] = Field(default_factory=list)


class JourneyRecoveryResponse(BaseModel):
    search_id: int
    saved_search_id: Optional[int] = None
    created_at: datetime
    original_journey: BookedTrainJourneyRequest
    disruption: DisruptionDetectionResult
    searched_modes: list[PreferredMode]
    agent_summary: str
    no_results_suggestion: Optional[str] = None
    data_disclaimer: str
    corridor_info: Optional[CorridorInfoSchema] = None
    web_search_results: list[WebSearchResultSchema] = Field(default_factory=list)
    routes: list[AlternativeRouteCardSchema]
    direct_routes: list[AlternativeRouteCardSchema] = Field(default_factory=list)
    connecting_routes: list[AlternativeRouteCardSchema] = Field(default_factory=list)
    multimodal_routes: list[AlternativeRouteCardSchema] = Field(default_factory=list)


class JourneySearchHistoryItem(BaseModel):
    id: int
    train_number: str
    train_name: Optional[str]
    from_station: str
    to_station: str
    journey_date: str
    scheduled_departure: str
    expected_departure: Optional[str] = None
    scheduled_arrival: Optional[str] = None
    reported_status: str
    selected_modes: list[PreferredMode]
    max_budget: Optional[float]
    preferred_departure_time: Optional[str]
    max_duration_minutes: Optional[int]
    total_results: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
