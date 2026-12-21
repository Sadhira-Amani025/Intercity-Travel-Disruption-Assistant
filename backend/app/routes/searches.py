from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.user import User
from app.schemas.chat_assistant import (
    AssistantChatSubmitRequest,
    AssistantChatTurnResponse,
    ChatSessionStateResponse,
)
from app.schemas.search_history import (
    DisruptionSearchCreateRequest,
    DisruptionSearchDetailResponse,
    DisruptionSearchSummaryResponse,
    SearchAssistantChatRequest,
    SearchAssistantChatResponse,
)
from app.services.chat_assistant_service import (
    clear_chat_session,
    get_chat_session_state,
    process_chat_turn,
)
from app.services.search_assistant_service import answer_searched_routes_query
from app.services.search_history_service import (
    delete_user_search,
    get_user_search_detail,
    list_user_searches,
    save_disruption_search_with_routes,
    serialize_search_detail,
)
from app.services.security import get_current_user

router = APIRouter(prefix="/api/searches", tags=["Search History"])


@router.post(
    "",
    response_model=DisruptionSearchDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save a new disruption search and its alternative routes",
)
def create_saved_search(
    payload: DisruptionSearchCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DisruptionSearchDetailResponse:
    row = save_disruption_search_with_routes(db, current_user.id, payload)
    return serialize_search_detail(row)


@router.get(
    "",
    response_model=list[DisruptionSearchSummaryResponse],
    summary="Retrieve the logged-in user's search history",
)
def get_saved_searches(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DisruptionSearchSummaryResponse]:
    return list_user_searches(db, current_user.id)


@router.get(
    "/assistant/session",
    response_model=ChatSessionStateResponse,
    summary="Restore or initialize AI Recovery Assistant session and context for None or a selected journey",
)
def get_assistant_session(
    search_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatSessionStateResponse:
    return get_chat_session_state(db=db, user_id=current_user.id, search_id=search_id)


@router.post(
    "/assistant/chat",
    response_model=AssistantChatTurnResponse,
    summary="Send a natural-language query to AI Recovery Assistant (None mode or Selected Journey mode)",
)
def submit_assistant_chat(
    payload: AssistantChatSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AssistantChatTurnResponse:
    return process_chat_turn(
        db=db,
        user_id=current_user.id,
        search_id=payload.search_id,
        user_text=payload.message,
        route_id=payload.route_id,
        route_context=payload.route_context,
    )


@router.delete(
    "/assistant/session",
    response_model=ChatSessionStateResponse,
    summary="Reset conversation history for None mode or a selected journey",
)
def reset_assistant_session(
    search_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatSessionStateResponse:
    return clear_chat_session(db=db, user_id=current_user.id, search_id=search_id)


@router.get(
    "/{search_id}",
    response_model=DisruptionSearchDetailResponse,
    summary="Retrieve one saved search with all its alternative routes",
)
def get_saved_search_by_id(
    search_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DisruptionSearchDetailResponse:
    return get_user_search_detail(db, current_user.id, search_id)


@router.delete(
    "/{search_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a specific search and its associated routes",
)
def delete_saved_search(
    search_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    delete_user_search(db, current_user.id, search_id)
    return {"message": "Search history record deleted successfully."}


@router.post(
    "/{search_id}/chat",
    response_model=SearchAssistantChatResponse,
    summary="Ask the AI Recovery Assistant questions about a searched recovery set and saved plans",
)
def chat_about_saved_search(
    search_id: int,
    payload: SearchAssistantChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchAssistantChatResponse:
    return answer_searched_routes_query(
        db=db,
        user_id=current_user.id,
        search_id=search_id,
        message=payload.message,
    )
