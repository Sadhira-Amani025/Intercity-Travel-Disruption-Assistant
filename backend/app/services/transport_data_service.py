import csv
import io
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.transport_schedule import TransportSchedule
from app.schemas.transport import (
    CsvUploadSummaryResponse,
    TransportScheduleCreateRequest,
    TransportScheduleUpdateRequest,
)

VALID_MODES = {"Train", "Bus", "Flight"}
VALID_STATUSES = {"On Time", "Delayed", "Cancelled", "Route Change", "Suspended", "Limited"}

CSV_TEMPLATE_HEADER = (
    "mode,operator_name,service_number,origin_city,destination_city,stops,"
    "departure_time,arrival_time,duration_minutes,fare,service_status,comfort_score,"
    "availability_note,booking_url\n"
    "Train,Vande Bharat Express,20677,Tirupati,Vijayawada,Nellore; Ongole; Tenali,"
    "09:15,13:45,270,1080.0,On Time,92,"
    "Check live availability on IRCTC,https://www.irctc.co.in/nget/train-search\n"
)


def list_schedules(
    db: Session,
    mode: Optional[str] = None,
    origin: Optional[str] = None,
    destination: Optional[str] = None,
    service_status: Optional[str] = None,
) -> list[TransportSchedule]:
    """Query managed transport schedules from SQLite with optional filters."""
    query = db.query(TransportSchedule)
    if mode:
        query = query.filter(func.lower(TransportSchedule.mode) == mode.strip().lower())
    if origin:
        query = query.filter(
            func.lower(TransportSchedule.origin_city).contains(origin.strip().lower())
        )
    if destination:
        query = query.filter(
            func.lower(TransportSchedule.destination_city).contains(destination.strip().lower())
        )
    if service_status:
        query = query.filter(
            func.lower(TransportSchedule.service_status) == service_status.strip().lower()
        )
    return query.order_by(
        TransportSchedule.origin_city.asc(),
        TransportSchedule.destination_city.asc(),
        TransportSchedule.departure_time.asc(),
    ).all()


def create_schedule(
    db: Session, payload: TransportScheduleCreateRequest
) -> TransportSchedule:
    """Create a new transport schedule record in SQLite."""
    if payload.origin_city.lower() == payload.destination_city.lower():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Origin city and destination city must be different.",
        )
    schedule = TransportSchedule(**payload.model_dump())
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return schedule


def update_schedule(
    db: Session, schedule_id: int, payload: TransportScheduleUpdateRequest
) -> TransportSchedule:
    """Update an existing transport schedule record in SQLite."""
    schedule = db.query(TransportSchedule).filter(TransportSchedule.id == schedule_id).first()
    if not schedule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transport schedule not found.",
        )
    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(schedule, key, value)
    if schedule.origin_city.lower() == schedule.destination_city.lower():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Origin city and destination city must be different.",
        )
    db.commit()
    db.refresh(schedule)
    return schedule


def delete_schedule(db: Session, schedule_id: int) -> None:
    """Delete a transport schedule record from SQLite."""
    schedule = db.query(TransportSchedule).filter(TransportSchedule.id == schedule_id).first()
    if not schedule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transport schedule not found.",
        )
    db.delete(schedule)
    db.commit()


def _normalize_mode(raw: str) -> str:
    cleaned = raw.strip().title()
    if cleaned not in VALID_MODES:
        raise ValueError(f"Unsupported mode '{raw}'. Expected Train, Bus, or Flight.")
    return cleaned


def _normalize_status(raw: str) -> str:
    cleaned = " ".join(raw.strip().split()).title()
    aliases = {
        "Ontime": "On Time",
        "On Time": "On Time",
        "Delayed": "Delayed",
        "Cancelled": "Cancelled",
        "Canceled": "Cancelled",
        "Route Change": "Route Change",
        "Suspended": "Suspended",
        "Limited": "Limited",
    }
    normalized = aliases.get(cleaned)
    if not normalized or normalized not in VALID_STATUSES:
        raise ValueError(f"Unsupported service_status '{raw}'.")
    return normalized


def upsert_schedules_from_csv(db: Session, csv_bytes: bytes) -> CsvUploadSummaryResponse:
    """Parse uploaded CSV transport schedule rows and insert or update matching service numbers."""
    try:
        decoded = csv_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file must be UTF-8 encoded text.",
        ) from exc

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded CSV file is empty or missing headers.",
        )

    required_cols = {
        "mode",
        "operator_name",
        "service_number",
        "origin_city",
        "destination_city",
        "departure_time",
        "arrival_time",
        "duration_minutes",
        "fare",
    }
    normalized_headers = {h.strip().lower() for h in reader.fieldnames if h}
    missing = sorted(required_cols - normalized_headers)
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"CSV missing required columns: {', '.join(missing)}",
        )

    inserted = 0
    updated = 0
    errors: list[str] = []

    for row_idx, raw_row in enumerate(reader, start=2):
        row = {k.strip().lower(): (v.strip() if v is not None else "") for k, v in raw_row.items() if k}
        if not any(row.values()):
            continue

        try:
            mode = _normalize_mode(row["mode"])
            operator_name = " ".join(row["operator_name"].split())
            service_number = " ".join(row["service_number"].split())
            origin_city = " ".join(row["origin_city"].split())
            destination_city = " ".join(row["destination_city"].split())
            if not operator_name or not service_number or not origin_city or not destination_city:
                raise ValueError("Operator, service_number, origin_city, and destination_city are required.")
            if origin_city.lower() == destination_city.lower():
                raise ValueError("Origin and destination cities must differ.")

            departure_time = row["departure_time"][-5:] if len(row["departure_time"]) >= 5 else row["departure_time"]
            arrival_time = row["arrival_time"][-5:] if len(row["arrival_time"]) >= 5 else row["arrival_time"]
            duration_minutes = int(float(row["duration_minutes"]))
            fare = float(row["fare"])
            if duration_minutes <= 0 or fare < 0:
                raise ValueError("Duration must be positive and fare cannot be negative.")

            service_status = _normalize_status(row.get("service_status") or "On Time")
            comfort_score = int(float(row.get("comfort_score") or (84 if mode == "Train" else 78 if mode == "Flight" else 68)))
            comfort_score = max(1, min(100, comfort_score))
            stops = row.get("stops") or None
            availability_note = (
                row.get("availability_note")
                or "Unverified — Sample/CSV Dataset (Check official booking site)"
            )
            booking_url = row.get("booking_url") or _default_booking_url(mode, operator_name)
            if not (booking_url.startswith("http://") or booking_url.startswith("https://")):
                booking_url = _default_booking_url(mode, operator_name)
            data_source = row.get("data_source") or "Admin CSV Upload (Sample Dataset)"

            existing = (
                db.query(TransportSchedule)
                .filter(
                    func.lower(TransportSchedule.service_number) == service_number.lower(),
                    func.lower(TransportSchedule.origin_city) == origin_city.lower(),
                    func.lower(TransportSchedule.destination_city) == destination_city.lower(),
                )
                .first()
            )
            if existing:
                existing.mode = mode
                existing.operator_name = operator_name
                existing.stops = stops
                existing.departure_time = departure_time
                existing.arrival_time = arrival_time
                existing.duration_minutes = duration_minutes
                existing.fare = fare
                existing.service_status = service_status
                existing.comfort_score = comfort_score
                existing.availability_note = availability_note
                existing.booking_url = booking_url
                existing.data_source = data_source
                existing.is_sample_data = True
                updated += 1
            else:
                db.add(
                    TransportSchedule(
                        mode=mode,
                        operator_name=operator_name,
                        service_number=service_number,
                        origin_city=origin_city,
                        destination_city=destination_city,
                        stops=stops,
                        departure_time=departure_time,
                        arrival_time=arrival_time,
                        duration_minutes=duration_minutes,
                        fare=fare,
                        service_status=service_status,
                        comfort_score=comfort_score,
                        availability_note=availability_note,
                        booking_url=booking_url,
                        data_source=data_source,
                        is_sample_data=True,
                    )
                )
                inserted += 1
        except Exception as exc:
            errors.append(f"Row {row_idx}: {exc}")

    db.commit()
    total_schedules = db.query(TransportSchedule).count()
    return CsvUploadSummaryResponse(
        inserted=inserted,
        updated=updated,
        errors=errors,
        total_schedules=total_schedules,
    )


def _default_booking_url(mode: str, operator_name: str) -> str:
    op = operator_name.lower()
    if "irctc" in op or "indian rail" in op or "vande" in op or "shatabdi" in op or "rajdhani" in op:
        return "https://www.irctc.co.in/nget/train-search"
    if "redbus" in op or "ksrtc" in op or "msrtc" in op or "apsrtc" in op or "tsrtc" in op:
        return "https://www.redbus.in"
    if "indigo" in op:
        return "https://www.goindigo.in"
    if "air india" in op:
        return "https://www.airindia.com"
    if mode == "Train":
        return "https://www.irctc.co.in/nget/train-search"
    if mode == "Bus":
        return "https://www.redbus.in"
    return "https://www.goindigo.in"
