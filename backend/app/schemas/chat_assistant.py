from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.journey_recovery import AlternativeRouteCardSchema


class ConversationContextSchema(BaseModel):
    selected_search_id: Optional[int] = None
    source: Optional[str] = None
    destination: Optional[str] = None
    travel_date: Optional[str] = None
    train_number: Optional[str] = None
    disruption_status: Optional[str] = None
    delay_minutes: int = 0
    last_transport_filter: Optional[str] = None
    pending_clarification: Optional[str] = None
    selected_route_id: Optional[str] = None
    max_budget: Optional[float] = None
    arrive_by_time: Optional[str] = None
    departure_preference: Optional[str] = None
    rejected_routes_count: int = 0
    displayed_routes_count: int = 0


class ChatMessageSchema(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    routes: list[AlternativeRouteCardSchema] = Field(default_factory=list)
    used_live_search: bool = False
    is_historical_data: bool = False
    intent: Optional[str] = None
    feasibility_classification: Optional[str] = None
    created_at: datetime


class ChatSessionStateResponse(BaseModel):
    session_id: int
    search_id: Optional[int] = None
    context: ConversationContextSchema
    messages: list[ChatMessageSchema] = Field(default_factory=list)
    current_routes: list[AlternativeRouteCardSchema] = Field(default_factory=list)


class AssistantChatSubmitRequest(BaseModel):
    search_id: Optional[int] = None
    message: str = Field(..., min_length=1, max_length=1200)
    route_id: Optional[str] = None
    route_context: Optional[dict] = None


class AssistantChatTurnResponse(BaseModel):
    session_id: int
    search_id: Optional[int] = None
    intent: str
    used_live_search: bool = False
    is_historical_data: bool = False
    needs_clarification: bool = False
    feasibility_classification: Optional[str] = None
    saved_plan_id: Optional[int] = None
    context: ConversationContextSchema
    user_message: ChatMessageSchema
    assistant_message: ChatMessageSchema
    current_routes: list[AlternativeRouteCardSchema] = Field(default_factory=list)
