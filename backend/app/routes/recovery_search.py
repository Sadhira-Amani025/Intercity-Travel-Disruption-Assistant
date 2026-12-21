import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.journey_search import JourneySearch
from app.models.user import User
from app.schemas.journey_recovery import (
    AlternativeRouteCardSchema,
    BookedTrainJourneyRequest,
    DisruptionCheckRequest,
    DisruptionDetectionResult,
    JourneyRecoveryResponse,
    JourneySearchHistoryItem,
    ModeSearchRequest,
    ModeSearchResponse,
    RankRoutesRequest,
    RankRoutesResponse,
    WebSearchQueryRequest,
    WebSearchQueryResponse,
    WebSearchResultSchema,
)
from app.schemas.search_history import DisruptionSearchCreateRequest
from app.services.ai_recovery_agent import (
    RECOVERY_DISCLAIMER,
    rank_routes,
    run_ai_recovery_agent,
    split_route_categories,
    to_corridor_schema,
)
from app.services.disruption_detector import detect_train_disruption
from app.services.route_search_engine import (
    search_alternative_buses,
    search_alternative_flights,
    search_alternative_trains,
    search_combined_routes,
)
from app.services.search_history_service import (
    route_cards_to_create_items,
    save_disruption_search_with_routes,
)
from app.services.security import get_current_user
from app.services.web_search_service import run_web_search_for_modes

router = APIRouter(prefix="/api/journey-recovery", tags=["Train Journey Recovery"])


@router.post("/disruption-check", response_model=DisruptionDetectionResult)
def check_train_disruption(
    payload: DisruptionCheckRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DisruptionDetectionResult:
    """Analyze original booked train delay or cancellation status."""
    if payload.from_station.lower() == payload.to_station.lower():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Source Station and Destination Station must be different.",
        )
    return detect_train_disruption(
        db,
        train_number=payload.train_number,
        train_name=payload.train_name,
        from_station=payload.from_station,
        to_station=payload.to_station,
        journey_date=payload.journey_date,
        scheduled_departure=payload.scheduled_departure,
        expected_departure=payload.expected_departure,
        scheduled_arrival=payload.scheduled_arrival,
        current_status=payload.current_status,
    )


@router.post("/search/trains", response_model=ModeSearchResponse)
def api_search_trains(
    payload: ModeSearchRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ModeSearchResponse:
    routes = search_alternative_trains(db, payload)
    return ModeSearchResponse(
        searched_modes=["Train"],
        routes=routes,
        data_disclaimer=RECOVERY_DISCLAIMER,
    )


@router.post("/search/buses", response_model=ModeSearchResponse)
def api_search_buses(
    payload: ModeSearchRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ModeSearchResponse:
    routes = search_alternative_buses(db, payload)
    return ModeSearchResponse(
        searched_modes=["Bus"],
        routes=routes,
        data_disclaimer=RECOVERY_DISCLAIMER,
    )


@router.post("/search/flights", response_model=ModeSearchResponse)
def api_search_flights(
    payload: ModeSearchRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ModeSearchResponse:
    routes = search_alternative_flights(db, payload)
    return ModeSearchResponse(
        searched_modes=["Flight"],
        routes=routes,
        data_disclaimer=RECOVERY_DISCLAIMER,
    )


@router.post("/search/combined", response_model=ModeSearchResponse)
def api_search_combined(
    payload: ModeSearchRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ModeSearchResponse:
    routes = search_combined_routes(db, payload)
    return ModeSearchResponse(
        searched_modes=payload.selected_modes,
        routes=routes,
        data_disclaimer=RECOVERY_DISCLAIMER,
    )


@router.post("/rank", response_model=RankRoutesResponse)
def api_rank_routes(
    payload: RankRoutesRequest,
    _: User = Depends(get_current_user),
) -> RankRoutesResponse:
    """Rank candidate routes by duration, fare, arrival time, and transfers."""
    ranked = rank_routes(payload.routes, payload.journey, payload.disruption)
    direct, connecting, multimodal = split_route_categories(ranked)
    return RankRoutesResponse(
        ranked_routes=ranked,
        direct_routes=direct,
        connecting_routes=connecting,
        multimodal_routes=multimodal,
    )


@router.post("/web-search", response_model=WebSearchQueryResponse)
def api_web_search(
    payload: WebSearchQueryRequest,
    _: User = Depends(get_current_user),
) -> WebSearchQueryResponse:
    """Run live web search & OpenStreetMap/OSRM geo routing for selected transport modes."""
    if payload.from_station.lower() == payload.to_station.lower():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Source Station and Destination Station must be different.",
        )
    geo, raw_results = run_web_search_for_modes(
        source=payload.from_station,
        destination=payload.to_station,
        journey_date=payload.journey_date,
        selected_modes=list(payload.selected_modes),
        use_web_search=True,
    )
    return WebSearchQueryResponse(
        searched_modes=payload.selected_modes,
        corridor_info=to_corridor_schema(geo),
        results=[WebSearchResultSchema(**item) for item in raw_results],
    )


@router.post(
    "/submit",
    response_model=JourneyRecoveryResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_journey_recovery(
    payload: BookedTrainJourneyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JourneyRecoveryResponse:
    """Submit booked train journey, analyze disruption, search selected modes (web + fallback), rank & save in SQLite."""
    if payload.from_station.lower() == payload.to_station.lower():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Source Station and Destination Station must be different.",
        )

    (
        disruption,
        routes,
        agent_summary,
        no_results_suggestion,
        corridor_info,
        web_search_results,
    ) = run_ai_recovery_agent(db, payload)
    direct, connecting, multimodal = split_route_categories(routes)

    safe_train_number = payload.train_number or "Not Specified"

    record = JourneySearch(
        user_id=current_user.id,
        train_number=safe_train_number,
        train_name=disruption.train_name,
        from_station=payload.from_station,
        to_station=payload.to_station,
        journey_date=payload.journey_date,
        scheduled_departure=payload.scheduled_departure,
        expected_departure=payload.expected_departure,
        scheduled_arrival=payload.scheduled_arrival or "",
        reported_status=payload.current_status,
        selected_modes_json=json.dumps(payload.selected_modes),
        max_budget=payload.max_budget,
        preferred_departure_time=payload.preferred_departure_time,
        max_duration_minutes=payload.max_duration_minutes,
        disruption_analysis_json=disruption.model_dump_json(),
        results_json=json.dumps([r.model_dump() for r in routes]),
        total_results=len(routes),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    saved_history = save_disruption_search_with_routes(
        db=db,
        user_id=current_user.id,
        payload=DisruptionSearchCreateRequest(
            train_number=safe_train_number,
            train_name=disruption.train_name,
            source=payload.from_station,
            destination=payload.to_station,
            journey_date=payload.journey_date,
            disruption_status=disruption.detected_status,
            selected_transport_modes=list(payload.selected_modes),
            scheduled_departure=payload.scheduled_departure,
            expected_departure=payload.expected_departure,
            delay_minutes=disruption.delay_minutes,
            max_budget=payload.max_budget,
            preferred_departure_time=payload.preferred_departure_time,
            max_duration_minutes=payload.max_duration_minutes,
            routes=route_cards_to_create_items(routes),
        ),
    )

    return JourneyRecoveryResponse(
        search_id=record.id,
        saved_search_id=saved_history.id,
        created_at=record.created_at,
        original_journey=payload,
        disruption=disruption,
        searched_modes=payload.selected_modes,
        agent_summary=agent_summary,
        no_results_suggestion=no_results_suggestion,
        data_disclaimer=RECOVERY_DISCLAIMER,
        corridor_info=corridor_info,
        web_search_results=web_search_results,
        routes=routes,
        direct_routes=direct,
        connecting_routes=connecting,
        multimodal_routes=multimodal,
    )


@router.get("/history", response_model=list[JourneySearchHistoryItem])
def list_journey_search_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JourneySearchHistoryItem]:
    rows = (
        db.query(JourneySearch)
        .filter(JourneySearch.user_id == current_user.id)
        .order_by(JourneySearch.created_at.desc(), JourneySearch.id.desc())
        .limit(20)
        .all()
    )
    items: list[JourneySearchHistoryItem] = []
    for row in rows:
        try:
            modes = json.loads(row.selected_modes_json)
        except Exception:
            modes = ["Train"]
        items.append(
            JourneySearchHistoryItem(
                id=row.id,
                train_number=row.train_number,
                train_name=row.train_name,
                from_station=row.from_station,
                to_station=row.to_station,
                journey_date=row.journey_date,
                scheduled_departure=row.scheduled_departure,
                expected_departure=row.expected_departure,
                scheduled_arrival=row.scheduled_arrival,
                reported_status=row.reported_status,
                selected_modes=modes,
                max_budget=row.max_budget,
                preferred_departure_time=row.preferred_departure_time,
                max_duration_minutes=row.max_duration_minutes,
                total_results=row.total_results,
                created_at=row.created_at,
            )
        )
    return items


@router.get("/history/{search_id}", response_model=JourneyRecoveryResponse)
def get_journey_search_detail(
    search_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JourneyRecoveryResponse:
    row = (
        db.query(JourneySearch)
        .filter(JourneySearch.id == search_id, JourneySearch.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Journey recovery search not found for your account.",
        )

    modes = json.loads(row.selected_modes_json)
    disruption = DisruptionDetectionResult.model_validate_json(row.disruption_analysis_json)
    raw_routes = json.loads(row.results_json)
    routes = [AlternativeRouteCardSchema.model_validate(item) for item in raw_routes]
    direct, connecting, multimodal = split_route_categories(routes)

    original = BookedTrainJourneyRequest(
        train_number=row.train_number,
        train_name=row.train_name,
        from_station=row.from_station,
        to_station=row.to_station,
        journey_date=row.journey_date,
        scheduled_departure=row.scheduled_departure,
        expected_departure=row.expected_departure,
        scheduled_arrival=row.scheduled_arrival or None,
        current_status=row.reported_status,  # type: ignore[arg-type]
        selected_modes=modes,
        max_budget=row.max_budget,
        preferred_departure_time=row.preferred_departure_time,
        max_duration_minutes=row.max_duration_minutes,
    )
    agent_summary = (
        f"Loaded saved search #{row.id}: Train {row.train_number} ({disruption.detected_status}) "
        f"from {row.from_station} to {row.to_station} with {len(routes)} alternative route(s)."
    )
    return JourneyRecoveryResponse(
        search_id=row.id,
        created_at=row.created_at,
        original_journey=original,
        disruption=disruption,
        searched_modes=modes,
        agent_summary=agent_summary,
        no_results_suggestion=(
            "No routes matched your saved criteria. Try searching again with relaxed preferences or more transport modes."
            if not routes
            else None
        ),
        data_disclaimer=RECOVERY_DISCLAIMER,
        routes=routes,
        direct_routes=direct,
        connecting_routes=connecting,
        multimodal_routes=multimodal,
    )
