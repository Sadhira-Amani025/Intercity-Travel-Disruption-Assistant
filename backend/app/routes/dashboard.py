import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.disruption import Disruption
from app.models.recovery_plan import RecoveryPlan
from app.models.transport_schedule import TransportSchedule
from app.models.travel_alert import TravelAlert
from app.models.trip import Trip
from app.models.user import User
from app.schemas.dashboard import (
    AnalyzeDisruptionRequest,
    DashboardOverviewResponse,
    DisruptionAlertResponse,
    DisruptionContextSchema,
    DisruptionCreateRequest,
    DisruptionResponse,
    DisruptionUpdateRequest,
    OriginalTripContextSchema,
    QuickSaveRouteRequest,
    RecoveryAnalysisResponse,
    RecoveryChatRequest,
    RecoveryChatResponse,
    RecoveryPlanCreateRequest,
    RecoveryPlanResponse,
    RecoveryPlanUpdateRequest,
    TripCreateRequest,
    TripResponse,
    TripUpdateRequest,
)
from app.services.recovery_assistant import (
    analyze_disruption,
    chat_with_recovery_assistant,
    serialize_plan_json_fields,
)
from app.services.security import get_current_user

router = APIRouter(prefix="/api", tags=["Traveler Dashboard"])


def _get_owned_trip(db: Session, trip_id: int, user_id: int) -> Trip:
    trip = db.query(Trip).filter(Trip.id == trip_id, Trip.user_id == user_id).first()
    if not trip:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trip not found for your account.",
        )
    return trip


def _get_owned_disruption(db: Session, disruption_id: int, user_id: int) -> Disruption:
    disruption = (
        db.query(Disruption)
        .filter(Disruption.id == disruption_id, Disruption.user_id == user_id)
        .first()
    )
    if not disruption:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Disruption report not found for your account.",
        )
    return disruption


def _serialize_disruption(disruption: Disruption, trip: Trip) -> DisruptionResponse:
    return DisruptionResponse(
        id=disruption.id,
        user_id=disruption.user_id,
        trip_id=disruption.trip_id,
        disruption_type=disruption.disruption_type,
        severity=disruption.severity,
        delay_minutes=disruption.delay_minutes,
        description=disruption.description or "",
        status=disruption.status,
        created_at=disruption.created_at,
        trip_source=trip.source,
        trip_destination=trip.destination,
        trip_transport_type=trip.transport_type,
        trip_travel_datetime=trip.travel_datetime,
        trip_passenger_count=trip.passenger_count,
        trip_budget=trip.budget,
    )


def _serialize_recovery_plan(
    plan: RecoveryPlan,
    trip: Trip | None = None,
    disruption: Disruption | None = None,
) -> RecoveryPlanResponse:
    booking_links, legs = serialize_plan_json_fields(plan)
    trip_obj = trip or plan.trip
    dis_obj = disruption or plan.disruption
    return RecoveryPlanResponse(
        id=plan.id,
        user_id=plan.user_id,
        trip_id=plan.trip_id,
        disruption_id=plan.disruption_id,
        source=plan.source,
        destination=plan.destination,
        recommended_mode=plan.recommended_mode,
        transport_combination=plan.transport_combination or plan.recommended_mode,
        operator_name=plan.operator_name,
        route_summary=plan.route_summary,
        departure_time=plan.departure_time,
        arrival_time=plan.arrival_time,
        duration_minutes=plan.duration_minutes,
        estimated_cost=plan.estimated_cost,
        transfer_locations=plan.transfer_locations or "Direct (No transfer)",
        connection_waiting_minutes=plan.connection_waiting_minutes or 0,
        ranking_category=plan.ranking_category,
        availability_status=(
            plan.availability_status
            or "Unverified — Sample Schedule (Verify availability on official carrier site)"
        ),
        booking_links=booking_links,
        legs=legs,
        feasibility_score=plan.feasibility_score,
        ai_rationale=plan.ai_rationale,
        data_source_label=plan.data_source_label,
        status=plan.status,
        created_at=plan.created_at,
        original_trip=(
            OriginalTripContextSchema(
                id=trip_obj.id,
                source=trip_obj.source,
                destination=trip_obj.destination,
                travel_datetime=trip_obj.travel_datetime,
                transport_type=trip_obj.transport_type,
                passenger_count=trip_obj.passenger_count,
                budget=trip_obj.budget,
                carrier_name=trip_obj.carrier_name,
                status=trip_obj.status,
            )
            if trip_obj
            else None
        ),
        disruption_info=(
            DisruptionContextSchema(
                id=dis_obj.id,
                disruption_type=dis_obj.disruption_type,
                severity=dis_obj.severity,
                delay_minutes=dis_obj.delay_minutes,
                description=dis_obj.description or "",
                status=dis_obj.status,
            )
            if dis_obj
            else None
        ),
    )


@router.get("/dashboard/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardOverviewResponse:
    now = datetime.now()
    total_trips = db.query(Trip).filter(Trip.user_id == current_user.id).count()
    upcoming_journeys = (
        db.query(Trip)
        .filter(
            Trip.user_id == current_user.id,
            Trip.travel_datetime >= now,
            Trip.status.notin_(["Cancelled", "Completed"]),
        )
        .count()
    )
    active_disruptions = (
        db.query(Disruption)
        .filter(Disruption.user_id == current_user.id, Disruption.status == "Active")
        .count()
    )
    recovery_plans = (
        db.query(RecoveryPlan).filter(RecoveryPlan.user_id == current_user.id).count()
    )
    return DashboardOverviewResponse(
        total_trips=total_trips,
        upcoming_journeys=upcoming_journeys,
        active_disruptions=active_disruptions,
        recovery_plans=recovery_plans,
    )


@router.get("/trips", response_model=list[TripResponse])
def list_trips(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TripResponse]:
    trips = (
        db.query(Trip)
        .filter(Trip.user_id == current_user.id)
        .order_by(Trip.travel_datetime.asc())
        .all()
    )
    return [TripResponse.model_validate(item) for item in trips]


@router.post("/trips", response_model=TripResponse, status_code=status.HTTP_201_CREATED)
def create_trip(
    payload: TripCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripResponse:
    if payload.source.lower() == payload.destination.lower():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Source and destination cities must be different.",
        )

    trip = Trip(
        user_id=current_user.id,
        source=payload.source,
        destination=payload.destination,
        travel_datetime=payload.travel_datetime.replace(tzinfo=None),
        transport_type=payload.transport_type,
        passenger_count=payload.passenger_count,
        budget=payload.budget,
        carrier_name=payload.carrier_name,
        notes=payload.notes,
        status="Scheduled",
    )
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return TripResponse.model_validate(trip)


@router.patch("/trips/{trip_id}", response_model=TripResponse)
def update_trip(
    trip_id: int,
    payload: TripUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TripResponse:
    trip = _get_owned_trip(db, trip_id, current_user.id)
    update_data = payload.model_dump(exclude_unset=True)
    next_source = update_data.get("source", trip.source)
    next_dest = update_data.get("destination", trip.destination)
    if next_source.lower() == next_dest.lower():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Source and destination cities must be different.",
        )
    if "travel_datetime" in update_data and update_data["travel_datetime"] is not None:
        update_data["travel_datetime"] = update_data["travel_datetime"].replace(tzinfo=None)
    for key, value in update_data.items():
        setattr(trip, key, value)
    db.commit()
    db.refresh(trip)
    return TripResponse.model_validate(trip)


@router.delete("/trips/{trip_id}", status_code=status.HTTP_200_OK)
def delete_trip(
    trip_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    trip = _get_owned_trip(db, trip_id, current_user.id)
    db.delete(trip)
    db.commit()
    return {"message": "Trip deleted successfully."}


@router.get("/disruptions", response_model=list[DisruptionResponse])
def list_disruptions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DisruptionResponse]:
    rows = (
        db.query(Disruption, Trip)
        .join(Trip, Disruption.trip_id == Trip.id)
        .filter(Disruption.user_id == current_user.id)
        .order_by(Disruption.created_at.desc())
        .all()
    )
    return [_serialize_disruption(disruption, trip) for disruption, trip in rows]


@router.post("/disruptions", response_model=DisruptionResponse, status_code=status.HTTP_201_CREATED)
def create_disruption(
    payload: DisruptionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DisruptionResponse:
    trip = _get_owned_trip(db, payload.trip_id, current_user.id)
    disruption = Disruption(
        user_id=current_user.id,
        trip_id=trip.id,
        disruption_type=payload.disruption_type,
        severity=payload.severity,
        delay_minutes=payload.delay_minutes,
        description=payload.description or "",
        status="Active",
    )
    trip.status = "Disrupted"
    db.add(disruption)
    db.commit()
    db.refresh(disruption)
    db.refresh(trip)
    return _serialize_disruption(disruption, trip)


@router.patch("/disruptions/{disruption_id}", response_model=DisruptionResponse)
def update_disruption_status(
    disruption_id: int,
    payload: DisruptionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DisruptionResponse:
    disruption = _get_owned_disruption(db, disruption_id, current_user.id)
    trip = _get_owned_trip(db, disruption.trip_id, current_user.id)
    disruption.status = payload.status
    if payload.status == "Resolved":
        remaining_active = (
            db.query(Disruption)
            .filter(
                Disruption.trip_id == trip.id,
                Disruption.id != disruption.id,
                Disruption.status == "Active",
            )
            .count()
        )
        if remaining_active == 0 and trip.status == "Disrupted":
            trip.status = "Recovered"
    else:
        trip.status = "Disrupted"
    db.commit()
    db.refresh(disruption)
    db.refresh(trip)
    return _serialize_disruption(disruption, trip)


@router.post("/recovery/analyze", response_model=RecoveryAnalysisResponse)
def run_recovery_analysis(
    payload: AnalyzeDisruptionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryAnalysisResponse:
    disruption = _get_owned_disruption(db, payload.disruption_id, current_user.id)
    trip = _get_owned_trip(db, disruption.trip_id, current_user.id)
    return analyze_disruption(trip=trip, disruption=disruption, db=db)


@router.post("/recovery/chat", response_model=RecoveryChatResponse)
def recovery_assistant_chat(
    payload: RecoveryChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryChatResponse:
    disruption = _get_owned_disruption(db, payload.disruption_id, current_user.id)
    trip = _get_owned_trip(db, disruption.trip_id, current_user.id)
    return chat_with_recovery_assistant(
        db=db,
        trip=trip,
        disruption=disruption,
        message=payload.message,
        history=payload.history,
    )


@router.get("/recovery/plans", response_model=list[RecoveryPlanResponse])
def list_recovery_plans(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RecoveryPlanResponse]:
    plans = (
        db.query(RecoveryPlan)
        .filter(RecoveryPlan.user_id == current_user.id)
        .order_by(RecoveryPlan.created_at.desc())
        .all()
    )
    return [_serialize_recovery_plan(item) for item in plans]


@router.post(
    "/recovery/plans",
    response_model=RecoveryPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
def save_recovery_plan(
    payload: RecoveryPlanCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryPlanResponse:
    trip = _get_owned_trip(db, payload.trip_id, current_user.id)
    disruption = None
    disruption_id = None
    if payload.disruption_id is not None:
        disruption = _get_owned_disruption(db, payload.disruption_id, current_user.id)
        disruption_id = disruption.id

    plan = RecoveryPlan(
        user_id=current_user.id,
        trip_id=trip.id,
        disruption_id=disruption_id,
        source=trip.source,
        destination=trip.destination,
        recommended_mode=payload.recommended_mode,
        transport_combination=payload.transport_combination or payload.recommended_mode,
        operator_name=payload.operator_name,
        route_summary=payload.route_summary,
        departure_time=payload.departure_time,
        arrival_time=payload.arrival_time,
        duration_minutes=payload.duration_minutes,
        estimated_cost=payload.estimated_cost,
        transfer_locations=payload.transfer_locations or "Direct (No transfer)",
        connection_waiting_minutes=payload.connection_waiting_minutes,
        ranking_category=payload.ranking_category,
        availability_status=payload.availability_status,
        booking_links_json=json.dumps([item.model_dump() for item in payload.booking_links]),
        legs_json=json.dumps([item.model_dump() for item in payload.legs]),
        feasibility_score=payload.feasibility_score,
        ai_rationale=payload.ai_rationale,
        data_source_label=payload.data_source_label,
        status="Saved",
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return _serialize_recovery_plan(plan, trip=trip, disruption=disruption)


@router.post(
    "/recovery/plans/from-route",
    response_model=RecoveryPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
def save_recovery_plan_from_route(
    payload: QuickSaveRouteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryPlanResponse:
    """Save an alternative recovery route directly from Journey Recovery Results into SQLite."""
    combo_value = (payload.transport_combination or payload.recommended_mode)[:80]
    dep_clean = payload.departure_time[:60]
    arr_clean = payload.arrival_time[:60]
    op_clean = payload.operator_name[:160]

    existing_plan = (
        db.query(RecoveryPlan)
        .filter(
            RecoveryPlan.user_id == current_user.id,
            RecoveryPlan.source == payload.source,
            RecoveryPlan.destination == payload.destination,
            RecoveryPlan.operator_name == op_clean,
            RecoveryPlan.transport_combination == combo_value,
            RecoveryPlan.departure_time == dep_clean,
        )
        .first()
    )
    if existing_plan:
        return _serialize_recovery_plan(existing_plan)

    trip = (
        db.query(Trip)
        .filter(
            Trip.user_id == current_user.id,
            Trip.source == payload.source,
            Trip.destination == payload.destination,
        )
        .order_by(Trip.created_at.desc())
        .first()
    )
    if not trip:
        try:
            dep_dt = datetime.strptime(
                f"{payload.journey_date[:10]} {payload.scheduled_departure[:5]}",
                "%Y-%m-%d %H:%M",
            )
        except Exception:
            dep_dt = datetime.utcnow()
        trip = Trip(
            user_id=current_user.id,
            source=payload.source,
            destination=payload.destination,
            travel_datetime=dep_dt,
            transport_type="Train",
            passenger_count=1,
            budget=max(payload.estimated_cost, 1000.0),
            carrier_name="Booked Journey",
            notes="Auto-linked when saving alternative recovery route",
            status="Disrupted",
        )
        db.add(trip)
        db.flush()

    normalized_legs: list[dict] = []
    for leg in payload.legs:
        if not isinstance(leg, dict):
            continue
        normalized_legs.append(
            {
                "mode": str(leg.get("mode") or payload.recommended_mode),
                "operator_name": str(leg.get("operator_name") or leg.get("service_name") or op_clean)[:160],
                "service_number": str(leg.get("service_number") or "")[:60],
                "origin_city": str(leg.get("origin_city") or leg.get("departure_location") or payload.source)[:120],
                "destination_city": str(leg.get("destination_city") or leg.get("destination_location") or payload.destination)[:120],
                "stops": leg.get("stops") or leg.get("intermediate_stops"),
                "departure_time": str(leg.get("departure_time") or leg.get("departure_datetime") or dep_clean)[:60],
                "arrival_time": str(leg.get("arrival_time") or leg.get("arrival_datetime") or arr_clean)[:60],
                "duration_minutes": max(0, int(leg.get("duration_minutes") or 0)),
                "fare_per_passenger": float(
                    leg["fare_per_passenger"]
                    if leg.get("fare_per_passenger") is not None
                    else (leg.get("estimated_fare") or 0.0)
                ),
                "service_status": str(leg.get("service_status") or "Verify on official website")[:120],
                "booking_url": str(leg.get("booking_url") or "")[:300],
            }
        )

    plan = RecoveryPlan(
        user_id=current_user.id,
        trip_id=trip.id,
        disruption_id=None,
        source=payload.source[:120],
        destination=payload.destination[:120],
        recommended_mode=payload.recommended_mode[:40],
        transport_combination=combo_value,
        operator_name=op_clean,
        route_summary=payload.route_summary[:300],
        departure_time=dep_clean,
        arrival_time=arr_clean,
        duration_minutes=max(1, payload.duration_minutes),
        estimated_cost=payload.estimated_cost,
        transfer_locations=(payload.transfer_locations or "Direct (No transfer)")[:240],
        connection_waiting_minutes=payload.connection_waiting_minutes,
        ranking_category=(payload.ranking_category or "")[:60] or None,
        availability_status=(payload.availability_status or "")[:180] or None,
        booking_links_json=json.dumps([item.model_dump() for item in payload.booking_links]),
        legs_json=json.dumps(normalized_legs),
        feasibility_score=payload.feasibility_score,
        ai_rationale=payload.ai_rationale[:600],
        data_source_label=payload.data_source_label[:160],
        status="Saved",
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return _serialize_recovery_plan(plan, trip=trip)


@router.patch("/recovery/plans/{plan_id}", response_model=RecoveryPlanResponse)
def update_recovery_plan_status(
    plan_id: int,
    payload: RecoveryPlanUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryPlanResponse:
    plan = (
        db.query(RecoveryPlan)
        .filter(RecoveryPlan.id == plan_id, RecoveryPlan.user_id == current_user.id)
        .first()
    )
    if not plan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recovery plan not found for your account.",
        )
    plan.status = payload.status
    if payload.status == "Applied":
        trip = db.query(Trip).filter(Trip.id == plan.trip_id, Trip.user_id == current_user.id).first()
        if trip:
            trip.status = "Recovered"
        if plan.disruption_id:
            disruption = (
                db.query(Disruption)
                .filter(
                    Disruption.id == plan.disruption_id,
                    Disruption.user_id == current_user.id,
                )
                .first()
            )
            if disruption:
                disruption.status = "Resolved"
    db.commit()
    db.refresh(plan)
    return _serialize_recovery_plan(plan)


@router.delete("/recovery/plans/{plan_id}", status_code=status.HTTP_200_OK)
def delete_recovery_plan(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    plan = (
        db.query(RecoveryPlan)
        .filter(RecoveryPlan.id == plan_id, RecoveryPlan.user_id == current_user.id)
        .first()
    )
    if not plan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recovery plan not found for your account.",
        )
    db.delete(plan)
    db.commit()
    return {"message": "Recovery plan deleted successfully."}


@router.get("/alerts", response_model=list[DisruptionAlertResponse])
def list_disruption_alerts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DisruptionAlertResponse]:
    alerts: list[DisruptionAlertResponse] = []

    active_rows = (
        db.query(Disruption, Trip)
        .join(Trip, Disruption.trip_id == Trip.id)
        .filter(Disruption.user_id == current_user.id, Disruption.status == "Active")
        .order_by(Disruption.created_at.desc())
        .all()
    )
    for disruption, trip in active_rows:
        alerts.append(
            DisruptionAlertResponse(
                id=f"user-disruption-{disruption.id}",
                title=f"Active {disruption.disruption_type}: {trip.source} -> {trip.destination}",
                message=disruption.description or f"Reported {disruption.disruption_type} on {trip.transport_type} journey.",
                transport_type=trip.transport_type,
                severity=disruption.severity,
                corridor=f"{trip.source} -> {trip.destination}",
                source_label="Your Reported Disruption",
                is_sample_data=False,
                created_at=disruption.created_at,
            )
        )

    user_trips = db.query(Trip).filter(Trip.user_id == current_user.id).all()
    user_corridors = {(t.source.strip().lower(), t.destination.strip().lower()) for t in user_trips}
    user_modes = {t.transport_type for t in user_trips}

    disrupted_schedules = (
        db.query(TransportSchedule)
        .filter(TransportSchedule.service_status.in_(["Delayed", "Cancelled", "Route Change", "Suspended"]))
        .order_by(TransportSchedule.updated_at.desc())
        .all()
    )
    for sched in disrupted_schedules:
        corridor_pair = (sched.origin_city.strip().lower(), sched.destination_city.strip().lower())
        if user_corridors and corridor_pair not in user_corridors and sched.mode not in user_modes:
            continue
        severity = "High" if sched.service_status in ("Cancelled", "Suspended") else "Medium"
        alerts.append(
            DisruptionAlertResponse(
                id=f"schedule-alert-{sched.id}",
                title=f"{sched.service_status}: {sched.operator_name} ({sched.service_number})",
                message=(
                    f"{sched.mode} service on {sched.origin_city} -> {sched.destination_city} "
                    f"(dep {sched.departure_time}) is marked '{sched.service_status}' in Transport Data."
                ),
                transport_type=sched.mode,
                severity=severity,
                corridor=f"{sched.origin_city} -> {sched.destination_city}",
                source_label="Transport Data Advisory (Sample)",
                is_sample_data=sched.is_sample_data,
                created_at=sched.updated_at,
            )
        )

    sample_query = db.query(TravelAlert).order_by(TravelAlert.created_at.desc())
    sample_rows = sample_query.all()
    for sample in sample_rows:
        if not user_modes or sample.transport_type in user_modes:
            alerts.append(
                DisruptionAlertResponse(
                    id=f"sample-alert-{sample.id}",
                    title=sample.title,
                    message=sample.message,
                    transport_type=sample.transport_type,
                    severity=sample.severity,
                    corridor=sample.corridor,
                    source_label=sample.source_label,
                    is_sample_data=sample.is_sample_data,
                    created_at=sample.created_at,
                )
            )

    return alerts
