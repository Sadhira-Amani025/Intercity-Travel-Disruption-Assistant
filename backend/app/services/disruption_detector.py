from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.transport_schedule import TransportSchedule
from app.schemas.journey_recovery import DisruptionDetectionResult
from app.services.web_search_service import match_indian_corridor_train, train_names_match

DEMO_DATA_SOURCE = "Sample/Demo Transport Dataset (Not Live Railway API)"
LIVE_RAIL_SOURCE = "Live Indian Railways Corridor (RailYatri / IRCTC)"


def parse_date_and_time(date_str: str, time_str: str) -> datetime:
    """Parse YYYY-MM-DD and HH:MM into a naive datetime."""
    clean_date = date_str.strip()[:10]
    clean_time = time_str.strip()[:5]
    return datetime.strptime(f"{clean_date} {clean_time}", "%Y-%m-%d %H:%M")


def _lookup_sample_train_by_number(db: Session, train_number: str) -> Optional[TransportSchedule]:
    return (
        db.query(TransportSchedule)
        .filter(
            func.lower(TransportSchedule.mode) == "train",
            func.lower(TransportSchedule.service_number) == train_number.strip().lower(),
        )
        .first()
    )


def _lookup_sample_train_by_name(db: Session, train_name: Optional[str]) -> Optional[TransportSchedule]:
    cleaned = (train_name or "").strip()
    if not cleaned:
        return None
    trains = (
        db.query(TransportSchedule)
        .filter(func.lower(TransportSchedule.mode) == "train")
        .all()
    )
    for row in trains:
        if train_names_match(row.operator_name, cleaned):
            return row
    return None


def detect_train_disruption(
    db: Session,
    *,
    train_number: Optional[str] = None,
    train_name: Optional[str] = None,
    from_station: str,
    to_station: str,
    journey_date: str,
    scheduled_departure: str,
    expected_departure: Optional[str] = None,
    scheduled_arrival: Optional[str] = None,
    current_status: str = "Delayed",
) -> DisruptionDetectionResult:
    """Analyze original booked journey details and calculate exact delay or cancellation status."""
    sched_dep_dt = parse_date_and_time(journey_date, scheduled_departure)
    sched_arr_dt: Optional[datetime] = None
    if scheduled_arrival:
        sched_arr_dt = parse_date_and_time(journey_date, scheduled_arrival)
        if sched_arr_dt <= sched_dep_dt:
            sched_arr_dt += timedelta(days=1)

    train_number_clean = (train_number or "").strip()
    if train_number_clean.lower() == "not specified":
        train_number_clean = ""

    db_num_match = (
        _lookup_sample_train_by_number(db, train_number_clean) if train_number_clean else None
    )
    db_name_match = _lookup_sample_train_by_name(db, train_name)

    live_eval = (
        match_indian_corridor_train(from_station, to_station, train_number_clean, train_name)
        if (train_number_clean or (train_name or "").strip())
        else {"num_match": None, "name_match": None}
    )
    live_num_match = live_eval.get("num_match")
    live_name_match = live_eval.get("name_match")

    user_train_name = (train_name or "").strip()
    resolved_train_name = user_train_name
    auto_retrieved = False
    is_live_match = False
    data_source_label = DEMO_DATA_SOURCE
    train_match_status = "Unverified (User Provided)"
    eval_note = ""

    if not train_number_clean and not user_train_name:
        resolved_train_name = f"{from_station} -> {to_station}"
        train_match_status = "Route Only"
    elif not user_train_name:
        if live_num_match:
            resolved_train_name = str(live_num_match.get("train_name") or "").strip()
            auto_retrieved = True
            is_live_match = True
            data_source_label = LIVE_RAIL_SOURCE
            train_match_status = "Auto-Retrieved from Train Number"
            eval_note = f"Auto-retrieved live Indian Railways name '{resolved_train_name}' for Train {train_number}."
        elif db_num_match:
            resolved_train_name = db_num_match.operator_name
            auto_retrieved = True
            train_match_status = "Auto-Retrieved from Train Number"
            eval_note = f"Auto-retrieved scheduled name '{resolved_train_name}' for Train {train_number}."
        else:
            resolved_train_name = f"Train {train_number} (User Provided)"
            train_match_status = "Unverified (User Provided)"
            eval_note = f"No live corridor record found for Train {train_number} on {from_station} -> {to_station}."
    else:
        # Evaluate BOTH train_number and train_name together against live RailYatri first, then SQLite
        if live_num_match and live_name_match:
            num_id = str(live_num_match.get("train_number") or "").strip()
            name_id = str(live_name_match.get("train_number") or "").strip()
            live_official_name = str(live_num_match.get("train_name") or "").strip()
            is_live_match = True
            data_source_label = LIVE_RAIL_SOURCE
            if num_id.lower() == name_id.lower():
                resolved_train_name = live_official_name or user_train_name
                train_match_status = "Verified Match (Number & Name)"
                eval_note = f"Verified both Train No. {train_number} and Train Name '{resolved_train_name}' on live corridor."
            else:
                train_match_status = "Number/Name Mismatch"
                eval_note = (
                    f"Mismatch detected: Train No. {train_number} is '{live_official_name}', "
                    f"whereas '{user_train_name}' operates as Train No. {name_id}; excluding both from alternatives."
                )
        elif live_num_match:
            live_official_name = str(live_num_match.get("train_name") or "").strip()
            is_live_match = True
            data_source_label = LIVE_RAIL_SOURCE
            if train_names_match(live_official_name, user_train_name):
                resolved_train_name = live_official_name
                train_match_status = "Verified Match (Number & Name)"
                eval_note = f"Verified both Train No. {train_number} and Train Name '{resolved_train_name}' on live corridor."
            else:
                train_match_status = "Number/Name Mismatch"
                eval_note = (
                    f"Mismatch detected: Train No. {train_number} on this route is '{live_official_name}', "
                    f"not '{user_train_name}'; excluding both from alternatives."
                )
        elif live_name_match:
            matched_num = str(live_name_match.get("train_number") or "").strip()
            matched_name = str(live_name_match.get("train_name") or "").strip()
            is_live_match = True
            data_source_label = LIVE_RAIL_SOURCE
            if matched_num.lower() == train_number.strip().lower():
                train_match_status = "Verified Match (Number & Name)"
                eval_note = f"Verified both Train No. {train_number} and Train Name '{matched_name}'."
            else:
                train_match_status = "Matched by Train Name"
                eval_note = (
                    f"Train No. {train_number} was not found on {from_station} -> {to_station}, "
                    f"but Train Name '{user_train_name}' matched live Train No. {matched_num} ({matched_name}); "
                    f"excluding both from alternatives."
                )
        elif db_num_match and db_name_match:
            if db_num_match.id == db_name_match.id:
                resolved_train_name = db_num_match.operator_name
                train_match_status = "Verified Match (Number & Name)"
                eval_note = f"Verified both Train No. {train_number} and Train Name '{resolved_train_name}' in schedule catalog."
            else:
                train_match_status = "Number/Name Mismatch"
                eval_note = (
                    f"Mismatch detected: Train No. {train_number} is '{db_num_match.operator_name}', "
                    f"whereas '{user_train_name}' is Train No. {db_name_match.service_number}."
                )
        elif db_num_match:
            if train_names_match(db_num_match.operator_name, user_train_name):
                resolved_train_name = db_num_match.operator_name
                train_match_status = "Verified Match (Number & Name)"
            else:
                train_match_status = "Number/Name Mismatch"
                eval_note = (
                    f"Mismatch detected: Train No. {train_number} in catalog is '{db_num_match.operator_name}', "
                    f"not '{user_train_name}'."
                )
        elif db_name_match:
            train_match_status = "Matched by Train Name"
            eval_note = (
                f"Train No. {train_number} not matched, but Train Name '{user_train_name}' matched "
                f"scheduled Train No. {db_name_match.service_number} ({db_name_match.operator_name})."
            )

    sample_match = db_num_match or db_name_match

    reported = current_status.strip()
    detected_status = reported
    if reported == "Running Normally" and sample_match and sample_match.service_status in {
        "Delayed",
        "Cancelled",
        "Suspended",
        "Route Change",
    }:
        detected_status = (
            "Cancelled"
            if sample_match.service_status in {"Cancelled", "Suspended"}
            else "Delayed"
        )

    is_cancelled = detected_status == "Cancelled"
    is_disrupted = detected_status in {"Delayed", "Cancelled", "Missed Connection"}

    sched_arr_str = sched_arr_dt.strftime("%Y-%m-%d %H:%M") if sched_arr_dt else None
    subject_label = (
        f"Train {train_number_clean} ({resolved_train_name})"
        if train_number_clean
        else f"Booked journey ({resolved_train_name})"
    )

    if is_cancelled:
        delay_minutes = 0
        est_dep_str = f"Cancelled (Scheduled {sched_dep_dt.strftime('%Y-%m-%d %H:%M')})"
        est_arr_str = (
            f"Cancelled (Scheduled {sched_arr_str})" if sched_arr_str else "Cancelled"
        )
        summary = (
            f"{subject_label} from {from_station} to {to_station} "
            f"on {journey_date} is Cancelled. Searching feasible alternatives departing after "
            f"{sched_dep_dt.strftime('%H:%M')}."
        )
    elif detected_status == "Missed Connection":
        delay_minutes = 0
        est_dep_str = f"Missed Connection (Scheduled {sched_dep_dt.strftime('%Y-%m-%d %H:%M')})"
        est_arr_str = (
            f"Missed Connection (Scheduled {sched_arr_str})"
            if sched_arr_str
            else "Missed Connection"
        )
        summary = (
            f"{subject_label} from {from_station} to {to_station} "
            f"on {journey_date} has a Missed Connection. Searching feasible alternative "
            f"routes departing after {sched_dep_dt.strftime('%H:%M')}."
        )
    elif detected_status == "Delayed":
        if expected_departure:
            exp_dep_dt = parse_date_and_time(journey_date, expected_departure)
            if exp_dep_dt < sched_dep_dt:
                exp_dep_dt += timedelta(days=1)
            delay_minutes = max(0, int((exp_dep_dt - sched_dep_dt).total_seconds() // 60))
            delay_source_note = "calculated from Scheduled vs. Expected Departure Time"
        else:
            seed_val = sum(ord(ch) for ch in (train_number_clean or f"{from_station}{to_station}"))
            delay_minutes = 45 + (seed_val % 5) * 15
            exp_dep_dt = sched_dep_dt + timedelta(minutes=delay_minutes)
            delay_source_note = "estimated using Sample/Demo delay profile"

        est_dep_str = exp_dep_dt.strftime("%Y-%m-%d %H:%M")
        if sched_arr_dt:
            est_arr_dt = sched_arr_dt + timedelta(minutes=delay_minutes)
            est_arr_str = est_arr_dt.strftime("%Y-%m-%d %H:%M")
        else:
            est_arr_str = None

        summary = (
            f"{subject_label} has a {delay_minutes}-minute delay "
            f"({delay_source_note}). Departure shifts from {sched_dep_dt.strftime('%H:%M')} "
            f"to {exp_dep_dt.strftime('%H:%M')}."
        )
    else:
        delay_minutes = 0
        est_dep_str = sched_dep_dt.strftime("%Y-%m-%d %H:%M")
        est_arr_str = sched_arr_str
        summary = (
            f"{subject_label} is Running Normally (0 min delay). "
            "Alternative routes in your selected modes are provided below for comparison."
        )

    summary_suffix = f" {eval_note}" if eval_note else ""

    return DisruptionDetectionResult(
        train_number=train_number_clean or "Not Specified",
        train_name=resolved_train_name,
        train_name_auto_retrieved=auto_retrieved,
        train_match_status=train_match_status,
        from_station=from_station,
        to_station=to_station,
        journey_date=journey_date,
        reported_status=reported,
        detected_status=detected_status,
        is_disrupted=is_disrupted,
        is_cancelled=is_cancelled,
        delay_minutes=delay_minutes,
        scheduled_departure_datetime=sched_dep_dt.strftime("%Y-%m-%d %H:%M"),
        estimated_departure_datetime=est_dep_str,
        scheduled_arrival_datetime=sched_arr_str,
        estimated_arrival_datetime=est_arr_str,
        detection_summary=f"{summary}{summary_suffix}",
        is_live_data=is_live_match,
        data_source_label=data_source_label,
    )
