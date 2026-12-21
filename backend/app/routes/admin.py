from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.connection import get_db
from app.models.admin import Admin
from app.models.chat_assistant import ChatMessage, ChatSession
from app.models.disruption import Disruption
from app.models.journey_search import JourneySearch
from app.models.password_reset_otp import PasswordResetOtp
from app.models.recovery_plan import RecoveryPlan
from app.models.search_history import AlternativeRoute, DisruptionSearch
from app.models.transport_schedule import TransportSchedule
from app.models.trip import Trip
from app.models.user import User
from app.schemas.admin_monitoring import (
    AdminMonitoredDisruption,
    AdminMonitoredOtp,
    AdminMonitoredPlan,
    AdminMonitoredSearch,
    AdminMonitoredUser,
    AdminMonitoringResponse,
    AdminSmtpTestResponse,
    AdminSystemMetrics,
    AdminUserActionResponse,
    AdminUserCreateRequest,
    AdminUserDetailResponse,
    AdminUserPasswordResetRequest,
    AdminUserTripSummary,
)
from app.schemas.auth import (
    AdminLoginRequest,
    AdminOverviewResponse,
    AdminPublic,
    ProfileUpdateRequest,
    TokenResponse,
    UserPublic,
    UserRegisterRequest,
)
from app.schemas.transport import (
    CsvUploadSummaryResponse,
    TransportScheduleCreateRequest,
    TransportScheduleResponse,
    TransportScheduleUpdateRequest,
)
from app.services.auth_service import authenticate_admin, register_user, update_user_profile
from app.services.email_service import (
    SmtpConfigurationError,
    SmtpDeliveryError,
    is_smtp_configured,
    send_email,
)
from app.services.security import get_current_admin, hash_password
from app.services.transport_data_service import (
    CSV_TEMPLATE_HEADER,
    create_schedule,
    delete_schedule,
    list_schedules,
    update_schedule,
    upsert_schedules_from_csv,
)

router = APIRouter(prefix="/api/admin", tags=["Administration"])


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate an administrator",
)
def admin_login(payload: AdminLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return authenticate_admin(db, payload)


@router.get(
    "/overview",
    response_model=AdminOverviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Protected administrator overview",
)
def admin_overview(
    current_admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> AdminOverviewResponse:
    total_users = db.query(User).count()
    total_admins = db.query(Admin).count()
    total_schedules = db.query(TransportSchedule).count()
    total_trips = db.query(Trip).count()
    active_disruptions = db.query(Disruption).filter(Disruption.status == "Active").count()
    return AdminOverviewResponse(
        admin=AdminPublic.model_validate(current_admin),
        total_users=total_users,
        total_admins=total_admins,
        module_status=(
            f"Platform Monitoring Active — {total_users} Travelers, "
            f"{total_schedules} Schedules, {active_disruptions} Active Disruptions"
        ),
    )


def _group_counts(db: Session, column) -> dict[int, int]:
    return {uid: cnt for uid, cnt in db.query(column, func.count()).group_by(column).all()}


@router.get(
    "/monitoring",
    response_model=AdminMonitoringResponse,
    status_code=status.HTTP_200_OK,
    summary="Comprehensive platform monitoring metrics and records for administrators",
)
def admin_monitoring(
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> AdminMonitoringResponse:
    active_settings = get_settings()
    smtp_ready = is_smtp_configured()
    sender_display = (
        active_settings.SMTP_FROM_EMAIL.strip() or active_settings.SMTP_USER.strip() or "Not Configured"
    )

    metrics = AdminSystemMetrics(
        total_users=db.query(User).count(),
        total_admins=db.query(Admin).count(),
        total_searches=db.query(DisruptionSearch).count(),
        total_alternative_routes=db.query(AlternativeRoute).count(),
        total_recovery_plans=db.query(RecoveryPlan).count(),
        recovered_plans_count=db.query(RecoveryPlan)
        .filter(RecoveryPlan.status.in_(["Applied", "Recovered"]))
        .count(),
        total_trips=db.query(Trip).count(),
        active_disruptions=db.query(Disruption).filter(Disruption.status == "Active").count(),
        total_disruptions=db.query(Disruption).count(),
        total_schedules=db.query(TransportSchedule).count(),
        total_chat_sessions=db.query(ChatSession).count(),
        total_chat_messages=db.query(ChatMessage).count(),
        total_otp_requests=db.query(PasswordResetOtp).count(),
        smtp_configured=smtp_ready,
        smtp_host=active_settings.SMTP_HOST,
        smtp_sender=sender_display,
    )

    all_users = db.query(User).order_by(User.id.desc()).all()
    user_lookup = {u.id: u for u in all_users}

    search_counts = _group_counts(db, DisruptionSearch.user_id)
    plan_counts = _group_counts(db, RecoveryPlan.user_id)
    recovered_counts = {
        uid: cnt
        for uid, cnt in db.query(RecoveryPlan.user_id, func.count())
        .filter(RecoveryPlan.status.in_(["Applied", "Recovered"]))
        .group_by(RecoveryPlan.user_id)
        .all()
    }
    trip_counts = _group_counts(db, Trip.user_id)
    chat_counts = _group_counts(db, ChatSession.user_id)

    monitored_users = [
        AdminMonitoredUser(
            id=u.id,
            full_name=u.full_name,
            email=u.email,
            mobile_number=u.mobile_number,
            created_at=u.created_at,
            searches_count=search_counts.get(u.id, 0),
            recovery_plans_count=plan_counts.get(u.id, 0),
            recovered_count=recovered_counts.get(u.id, 0),
            trips_count=trip_counts.get(u.id, 0),
            chat_sessions_count=chat_counts.get(u.id, 0),
        )
        for u in all_users
    ]

    route_counts_by_search = _group_counts(db, AlternativeRoute.search_id)
    search_rows = db.query(DisruptionSearch).order_by(DisruptionSearch.id.desc()).limit(30).all()
    monitored_searches = [
        AdminMonitoredSearch(
            id=s.id,
            user_id=s.user_id,
            user_name=user_lookup[s.user_id].full_name if s.user_id in user_lookup else f"User #{s.user_id}",
            user_email=user_lookup[s.user_id].email if s.user_id in user_lookup else "",
            source=s.source,
            destination=s.destination,
            journey_date=s.journey_date,
            disruption_status=s.disruption_status,
            selected_transport_modes=s.selected_transport_modes,
            delay_minutes=s.delay_minutes,
            routes_count=route_counts_by_search.get(s.id, 0),
            created_at=s.created_at,
        )
        for s in search_rows
    ]

    plan_rows = db.query(RecoveryPlan).order_by(RecoveryPlan.id.desc()).limit(30).all()
    monitored_plans = [
        AdminMonitoredPlan(
            id=p.id,
            user_id=p.user_id,
            user_name=user_lookup[p.user_id].full_name if p.user_id in user_lookup else f"User #{p.user_id}",
            user_email=user_lookup[p.user_id].email if p.user_id in user_lookup else "",
            source=p.source,
            destination=p.destination,
            recommended_mode=p.recommended_mode,
            operator_name=p.operator_name,
            departure_time=p.departure_time,
            arrival_time=p.arrival_time,
            duration_minutes=p.duration_minutes,
            estimated_cost=p.estimated_cost,
            status=p.status,
            created_at=p.created_at,
        )
        for p in plan_rows
    ]

    trips_by_id = {t.id: t for t in db.query(Trip).all()}
    disruption_rows = db.query(Disruption).order_by(Disruption.id.desc()).limit(30).all()
    monitored_disruptions = [
        AdminMonitoredDisruption(
            id=d.id,
            user_id=d.user_id,
            user_name=user_lookup[d.user_id].full_name if d.user_id in user_lookup else f"User #{d.user_id}",
            trip_id=d.trip_id,
            source=trips_by_id[d.trip_id].source if d.trip_id in trips_by_id else None,
            destination=trips_by_id[d.trip_id].destination if d.trip_id in trips_by_id else None,
            disruption_type=d.disruption_type,
            severity=d.severity,
            delay_minutes=d.delay_minutes or 0,
            status=d.status,
            description=d.description,
            created_at=d.created_at,
        )
        for d in disruption_rows
    ]

    otp_rows = db.query(PasswordResetOtp).order_by(PasswordResetOtp.id.desc()).limit(20).all()
    monitored_otps = [
        AdminMonitoredOtp(
            id=o.id,
            email=o.email,
            attempts=o.attempts,
            is_used=o.is_used,
            expires_at=o.expires_at,
            created_at=o.created_at,
        )
        for o in otp_rows
    ]

    return AdminMonitoringResponse(
        metrics=metrics,
        users=monitored_users,
        recent_searches=monitored_searches,
        recovery_plans=monitored_plans,
        disruptions=monitored_disruptions,
        otp_audit=monitored_otps,
    )


@router.post(
    "/test-smtp",
    response_model=AdminSmtpTestResponse,
    status_code=status.HTTP_200_OK,
    summary="Send an SMTP diagnostic test email to the logged-in administrator",
)
def admin_test_smtp(
    current_admin: Admin = Depends(get_current_admin),
) -> AdminSmtpTestResponse:
    try:
        send_email(
            recipient_email=current_admin.email,
            subject="TravelAssist SMTP Verification Test",
            text_body=(
                f"Hello {current_admin.username},\n\n"
                "This test email confirms that your TravelAssist SMTP server settings are working correctly.\n"
                "— TravelAssist Admin Console"
            ),
        )
    except (SmtpConfigurationError, SmtpDeliveryError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return AdminSmtpTestResponse(
        status="sent",
        message=f"SMTP verification email delivered to {current_admin.email}.",
        recipient=current_admin.email,
    )


@router.post(
    "/users",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new traveler user account as administrator",
)
def admin_create_user(
    payload: AdminUserCreateRequest,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> UserPublic:
    reg_payload = UserRegisterRequest(
        full_name=payload.full_name,
        email=payload.email,
        mobile_number=payload.mobile_number,
        password=payload.password,
        confirm_password=payload.password,
    )
    user = register_user(db, reg_payload)
    return UserPublic.model_validate(user)


@router.get(
    "/users/{user_id}",
    response_model=AdminUserDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get full activity details for a specific traveler account",
)
def admin_get_user_detail(
    user_id: int,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> AdminUserDetailResponse:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Traveler user not found.")

    search_rows = (
        db.query(DisruptionSearch)
        .filter(DisruptionSearch.user_id == user_id)
        .order_by(DisruptionSearch.id.desc())
        .all()
    )
    plan_rows = (
        db.query(RecoveryPlan)
        .filter(RecoveryPlan.user_id == user_id)
        .order_by(RecoveryPlan.id.desc())
        .all()
    )
    trip_rows = db.query(Trip).filter(Trip.user_id == user_id).order_by(Trip.id.desc()).all()
    disruption_rows = (
        db.query(Disruption)
        .filter(Disruption.user_id == user_id)
        .order_by(Disruption.id.desc())
        .all()
    )
    chat_count = db.query(ChatSession).filter(ChatSession.user_id == user_id).count()

    monitored_user = AdminMonitoredUser(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        mobile_number=user.mobile_number,
        created_at=user.created_at,
        searches_count=len(search_rows),
        recovery_plans_count=len(plan_rows),
        recovered_count=sum(1 for p in plan_rows if p.status in ("Applied", "Recovered")),
        trips_count=len(trip_rows),
        chat_sessions_count=chat_count,
    )

    trips_by_id = {t.id: t for t in trip_rows}
    return AdminUserDetailResponse(
        user=monitored_user,
        searches=[
            AdminMonitoredSearch(
                id=s.id,
                user_id=user.id,
                user_name=user.full_name,
                user_email=user.email,
                source=s.source,
                destination=s.destination,
                journey_date=s.journey_date,
                disruption_status=s.disruption_status,
                selected_transport_modes=s.selected_transport_modes,
                delay_minutes=s.delay_minutes,
                routes_count=len(s.alternative_routes or []),
                created_at=s.created_at,
            )
            for s in search_rows
        ],
        recovery_plans=[
            AdminMonitoredPlan(
                id=p.id,
                user_id=user.id,
                user_name=user.full_name,
                user_email=user.email,
                source=p.source,
                destination=p.destination,
                recommended_mode=p.recommended_mode,
                operator_name=p.operator_name,
                departure_time=p.departure_time,
                arrival_time=p.arrival_time,
                duration_minutes=p.duration_minutes,
                estimated_cost=p.estimated_cost,
                status=p.status,
                created_at=p.created_at,
            )
            for p in plan_rows
        ],
        trips=[
            AdminUserTripSummary(
                id=t.id,
                source_city=t.source,
                destination_city=t.destination,
                travel_date=str(t.travel_datetime),
                transport_type=t.transport_type,
                passenger_count=t.passenger_count,
                budget=t.budget,
                created_at=t.created_at,
            )
            for t in trip_rows
        ],
        disruptions=[
            AdminMonitoredDisruption(
                id=d.id,
                user_id=user.id,
                user_name=user.full_name,
                trip_id=d.trip_id,
                source=trips_by_id[d.trip_id].source if d.trip_id in trips_by_id else None,
                destination=trips_by_id[d.trip_id].destination if d.trip_id in trips_by_id else None,
                disruption_type=d.disruption_type,
                severity=d.severity,
                delay_minutes=d.delay_minutes or 0,
                status=d.status,
                description=d.description,
                created_at=d.created_at,
            )
            for d in disruption_rows
        ],
    )


@router.patch(
    "/users/{user_id}",
    response_model=UserPublic,
    status_code=status.HTTP_200_OK,
    summary="Update a traveler account's profile details as administrator",
)
def admin_update_user(
    user_id: int,
    payload: ProfileUpdateRequest,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> UserPublic:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Traveler user not found.")
    updated = update_user_profile(db, user, payload)
    return UserPublic.model_validate(updated)


@router.post(
    "/users/{user_id}/reset-password",
    response_model=AdminUserActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Set a new password for a traveler account as administrator",
)
def admin_reset_user_password(
    user_id: int,
    payload: AdminUserPasswordResetRequest,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> AdminUserActionResponse:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Traveler user not found.")
    user.hashed_password = hash_password(payload.new_password)
    db.commit()
    return AdminUserActionResponse(
        message=f"Password updated for traveler #{user.id} ({user.email}).",
        user_id=user.id,
    )


@router.delete(
    "/users/{user_id}",
    response_model=AdminUserActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a traveler account and associated records as administrator",
)
def admin_delete_user(
    user_id: int,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> AdminUserActionResponse:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Traveler user not found.")

    # Clean up dependent rows explicitly since SQLite FK cascade may not be enabled per connection
    for chat_sess in db.query(ChatSession).filter(ChatSession.user_id == user_id).all():
        db.delete(chat_sess)
    for search_row in db.query(DisruptionSearch).filter(DisruptionSearch.user_id == user_id).all():
        db.delete(search_row)
    db.query(RecoveryPlan).filter(RecoveryPlan.user_id == user_id).delete(synchronize_session=False)
    db.query(Disruption).filter(Disruption.user_id == user_id).delete(synchronize_session=False)
    db.query(Trip).filter(Trip.user_id == user_id).delete(synchronize_session=False)
    db.query(JourneySearch).filter(JourneySearch.user_id == user_id).delete(synchronize_session=False)
    db.query(PasswordResetOtp).filter(PasswordResetOtp.user_id == user_id).delete(synchronize_session=False)
    db.delete(user)
    db.commit()
    return AdminUserActionResponse(
        message=f"Traveler account #{user_id} and associated records removed.",
        user_id=user_id,
    )


@router.get(
    "/schedules",
    response_model=list[TransportScheduleResponse],
    summary="List managed transport schedules",
)
def admin_list_schedules(
    mode: Optional[str] = Query(default=None),
    origin: Optional[str] = Query(default=None),
    destination: Optional[str] = Query(default=None),
    service_status: Optional[str] = Query(default=None),
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> list[TransportScheduleResponse]:
    rows = list_schedules(
        db, mode=mode, origin=origin, destination=destination, service_status=service_status
    )
    return [TransportScheduleResponse.model_validate(row) for row in rows]


@router.post(
    "/schedules",
    response_model=TransportScheduleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a transport schedule",
)
def admin_create_schedule(
    payload: TransportScheduleCreateRequest,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> TransportScheduleResponse:
    row = create_schedule(db, payload)
    return TransportScheduleResponse.model_validate(row)


@router.patch(
    "/schedules/{schedule_id}",
    response_model=TransportScheduleResponse,
    summary="Update a transport schedule",
)
def admin_update_schedule(
    schedule_id: int,
    payload: TransportScheduleUpdateRequest,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> TransportScheduleResponse:
    row = update_schedule(db, schedule_id, payload)
    return TransportScheduleResponse.model_validate(row)


@router.delete(
    "/schedules/{schedule_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a transport schedule",
)
def admin_delete_schedule(
    schedule_id: int,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    delete_schedule(db, schedule_id)
    return {"message": "Transport schedule deleted successfully."}


@router.get(
    "/schedules/csv-template",
    response_class=PlainTextResponse,
    summary="Download sample CSV template for schedule upload",
)
def admin_schedule_csv_template(
    _: Admin = Depends(get_current_admin),
) -> PlainTextResponse:
    return PlainTextResponse(
        content=CSV_TEMPLATE_HEADER,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=transport_schedules_template.csv"},
    )


@router.post(
    "/schedules/upload-csv",
    response_model=CsvUploadSummaryResponse,
    summary="Upload CSV to insert or update transport schedules",
)
async def admin_upload_schedules_csv(
    request: Request,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> CsvUploadSummaryResponse:
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        payload = await request.json()
        csv_text = payload.get("csv_content", "") if isinstance(payload, dict) else ""
        if not csv_text.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="csv_content is required.",
            )
        content = csv_text.encode("utf-8")
    else:
        content = await request.body()
    return upsert_schedules_from_csv(db, content)
