import hashlib
import json
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.search_history import AlternativeRoute, DisruptionSearch
from app.schemas.search_history import (
    AlternativeRouteCreate,
    AlternativeRouteResponse,
    DisruptionSearchCreateRequest,
    DisruptionSearchDetailResponse,
    DisruptionSearchSummaryResponse,
)

HISTORICAL_NOTICE = (
    "These are previously saved results. Timings, fares and availability may have changed. "
    "Verify before booking."
)


def _compute_dedupe_signature(user_id: int, payload: DisruptionSearchCreateRequest) -> str:
    canonical = {
        "user_id": user_id,
        "train_number": payload.train_number.strip().lower(),
        "source": payload.source.strip().lower(),
        "destination": payload.destination.strip().lower(),
        "journey_date": payload.journey_date.strip(),
        "disruption_status": payload.disruption_status.strip().lower(),
        "modes": sorted(m.strip().lower() for m in payload.selected_transport_modes),
        "scheduled_departure": (payload.scheduled_departure or "").strip(),
        "expected_departure": (payload.expected_departure or "").strip(),
        "max_budget": payload.max_budget,
        "preferred_departure_time": (payload.preferred_departure_time or "").strip(),
        "max_duration_minutes": payload.max_duration_minutes,
        "routes": [
            (
                r.transport_mode,
                r.service_name,
                r.departure_time,
                r.arrival_time,
                round(r.estimated_fare, 2),
            )
            for r in payload.routes
        ],
    }
    raw = json.dumps(canonical, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _parse_json_list(raw: str | None) -> list:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


def _serialize_route(route: AlternativeRoute) -> AlternativeRouteResponse:
    return AlternativeRouteResponse(
        id=route.id,
        search_id=route.search_id,
        transport_mode=route.transport_mode,
        service_name=route.service_name,
        source=route.source,
        destination=route.destination,
        intermediate_stops=route.intermediate_stops,
        departure_time=route.departure_time,
        arrival_time=route.arrival_time,
        journey_duration=route.journey_duration,
        estimated_fare=route.estimated_fare,
        number_of_transfers=route.number_of_transfers,
        availability_status=route.availability_status,
        booking_url=route.booking_url,
        route_category=route.route_category,
        service_number=route.service_number,
        transfer_details=route.transfer_details,
        booking_links=_parse_json_list(route.booking_links_json),
        segments=_parse_json_list(route.segments_json),
        ai_explanation=route.ai_explanation,
    )


def serialize_search_summary(search: DisruptionSearch) -> DisruptionSearchSummaryResponse:
    modes = _parse_json_list(search.selected_transport_modes)
    return DisruptionSearchSummaryResponse(
        id=search.id,
        user_id=search.user_id,
        train_number=search.train_number,
        train_name=search.train_name,
        source=search.source,
        destination=search.destination,
        journey_date=search.journey_date,
        disruption_status=search.disruption_status,
        selected_transport_modes=[str(m) for m in modes],
        scheduled_departure=search.scheduled_departure,
        expected_departure=search.expected_departure,
        delay_minutes=search.delay_minutes or 0,
        max_budget=search.max_budget,
        preferred_departure_time=search.preferred_departure_time,
        max_duration_minutes=search.max_duration_minutes,
        routes_count=len(search.alternative_routes),
        created_at=search.created_at,
    )


def serialize_search_detail(search: DisruptionSearch) -> DisruptionSearchDetailResponse:
    summary = serialize_search_summary(search)
    return DisruptionSearchDetailResponse(
        **summary.model_dump(),
        historical_notice=HISTORICAL_NOTICE,
        alternative_routes=[_serialize_route(r) for r in search.alternative_routes],
    )


def save_disruption_search_with_routes(
    db: Session,
    user_id: int,
    payload: DisruptionSearchCreateRequest,
) -> DisruptionSearch:
    """Save a disruption search and all generated alternative routes into SQLite, preventing duplicates."""
    signature = _compute_dedupe_signature(user_id, payload)
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=5)

    try:
        existing = (
            db.query(DisruptionSearch)
            .filter(
                DisruptionSearch.user_id == user_id,
                DisruptionSearch.dedupe_signature == signature,
            )
            .order_by(DisruptionSearch.id.desc())
            .first()
        )
        if existing is not None:
            created_at = existing.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            if created_at >= cutoff:
                return existing

        search_row = DisruptionSearch(
            user_id=user_id,
            train_number=payload.train_number.strip(),
            train_name=(payload.train_name or "").strip() or None,
            source=payload.source.strip(),
            destination=payload.destination.strip(),
            journey_date=payload.journey_date.strip(),
            disruption_status=payload.disruption_status.strip(),
            selected_transport_modes=json.dumps(payload.selected_transport_modes),
            scheduled_departure=payload.scheduled_departure,
            expected_departure=payload.expected_departure,
            delay_minutes=payload.delay_minutes,
            max_budget=payload.max_budget,
            preferred_departure_time=payload.preferred_departure_time,
            max_duration_minutes=payload.max_duration_minutes,
            dedupe_signature=signature,
        )
        db.add(search_row)
        db.flush()

        for route in payload.routes:
            db.add(
                AlternativeRoute(
                    search_id=search_row.id,
                    transport_mode=route.transport_mode,
                    service_name=route.service_name,
                    source=route.source,
                    destination=route.destination,
                    intermediate_stops=route.intermediate_stops,
                    departure_time=route.departure_time,
                    arrival_time=route.arrival_time,
                    journey_duration=route.journey_duration,
                    estimated_fare=route.estimated_fare,
                    number_of_transfers=route.number_of_transfers,
                    availability_status=route.availability_status,
                    booking_url=route.booking_url,
                    route_category=route.route_category,
                    service_number=route.service_number,
                    transfer_details=route.transfer_details,
                    booking_links_json=json.dumps(route.booking_links),
                    segments_json=json.dumps(route.segments),
                    ai_explanation=route.ai_explanation,
                )
            )

        db.commit()
        db.refresh(search_row)
        return search_row
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to store search history in SQLite.",
        ) from exc


def list_user_searches(db: Session, user_id: int) -> list[DisruptionSearchSummaryResponse]:
    rows = (
        db.query(DisruptionSearch)
        .filter(DisruptionSearch.user_id == user_id)
        .order_by(DisruptionSearch.created_at.desc(), DisruptionSearch.id.desc())
        .all()
    )
    return [serialize_search_summary(row) for row in rows]


def get_user_search_detail(
    db: Session, user_id: int, search_id: int
) -> DisruptionSearchDetailResponse:
    row = (
        db.query(DisruptionSearch)
        .filter(DisruptionSearch.id == search_id, DisruptionSearch.user_id == user_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved search record not found for your account.",
        )
    return serialize_search_detail(row)


def delete_user_search(db: Session, user_id: int, search_id: int) -> None:
    row = (
        db.query(DisruptionSearch)
        .filter(DisruptionSearch.id == search_id, DisruptionSearch.user_id == user_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved search record not found for your account.",
        )
    try:
        db.delete(row)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete saved search record.",
        ) from exc


def route_cards_to_create_items(routes) -> list[AlternativeRouteCreate]:
    """Convert AI recovery route card schemas into AlternativeRouteCreate records."""
    items: list[AlternativeRouteCreate] = []
    for r in routes:
        items.append(
            AlternativeRouteCreate(
                transport_mode=r.transport_mode,
                service_name=r.service_name_or_number,
                source=r.departure_location,
                destination=r.destination_location,
                intermediate_stops=r.intermediate_stops,
                departure_time=r.departure_datetime,
                arrival_time=r.arrival_datetime,
                journey_duration=r.total_duration_minutes,
                estimated_fare=r.estimated_fare,
                number_of_transfers=r.transfers_count,
                availability_status=r.availability_status,
                booking_url=r.booking_url,
                route_category=r.route_category,
                service_number=r.service_number,
                transfer_details=r.transfer_details,
                booking_links=r.booking_links,
                segments=[seg.model_dump() for seg in r.segments],
                ai_explanation=r.ai_explanation,
            )
        )
    return items
