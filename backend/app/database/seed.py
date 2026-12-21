import logging

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.connection import Base, SessionLocal, engine, ensure_sqlite_schema
import app.models  # noqa: F401
from app.models.admin import Admin
from app.models.transport_schedule import TransportSchedule
from app.models.travel_alert import TravelAlert
from app.services.security import hash_password

logger = logging.getLogger(__name__)

SAMPLE_TRAVEL_ALERTS = [
    {
        "title": "Indian Railways Advisory: Corridor Signal Maintenance",
        "message": "Check live IRCTC/NTES running status for potential 15-30 minute delays on intercity rail corridors.",
        "transport_type": "Train",
        "severity": "Medium",
        "corridor": "Indian Railways Network",
        "source_label": "Web Search Reference",
        "is_sample_data": True,
    },
    {
        "title": "Intercity Bus Advisory: Highway Express Diversion",
        "message": "Check RedBus / state RTC (APSRTC, KSRTC, MSRTC) portals for express highway bypass coach updates.",
        "transport_type": "Bus",
        "severity": "Low",
        "corridor": "Indian Highway Coach Terminals",
        "source_label": "Web Search Reference",
        "is_sample_data": True,
    },
    {
        "title": "Domestic Air Advisory: Airport Weather Check",
        "message": "Check IndiGo / Air India Express live status and arrive early for domestic Indian flights.",
        "transport_type": "Flight",
        "severity": "High",
        "corridor": "Indian Domestic Air Corridors",
        "source_label": "Web Search Reference",
        "is_sample_data": True,
    },
]

SAMPLE_TRANSPORT_SCHEDULES = [
    {
        "mode": "Train",
        "operator_name": "Indian Railways Vande Bharat Express",
        "service_number": "22225",
        "origin_city": "Mumbai",
        "destination_city": "Pune",
        "stops": "Mumbai CSMT; Dadar; Thane; Lonavala; Pune Jn",
        "departure_time": "07:10",
        "arrival_time": "10:15",
        "duration_minutes": 185,
        "fare": 760.0,
        "service_status": "On Time",
        "comfort_score": 90,
        "booking_url": "https://www.irctc.co.in/nget/train-search",
    },
    {
        "mode": "Bus",
        "operator_name": "MSRTC Shivneri Express",
        "service_number": "SHV-408",
        "origin_city": "Mumbai",
        "destination_city": "Pune",
        "stops": "Dadar East; Vashi; Express Highway; Wakad; Pune Station",
        "departure_time": "08:30",
        "arrival_time": "12:00",
        "duration_minutes": 210,
        "fare": 520.0,
        "service_status": "On Time",
        "comfort_score": 76,
        "booking_url": "https://www.redbus.in",
    },
    {
        "mode": "Flight",
        "operator_name": "IndiGo Domestic",
        "service_number": "6E-512",
        "origin_city": "Mumbai",
        "destination_city": "Bengaluru",
        "stops": "BOM Mumbai -> BLR Bengaluru",
        "departure_time": "10:45",
        "arrival_time": "12:30",
        "duration_minutes": 105,
        "fare": 4200.0,
        "service_status": "On Time",
        "comfort_score": 82,
        "booking_url": "https://www.goindigo.in",
    },
    {
        "mode": "Train",
        "operator_name": "Indian Railways Udyan Express",
        "service_number": "11301",
        "origin_city": "Mumbai",
        "destination_city": "Bengaluru",
        "stops": "Mumbai CSMT; Pune; Solapur; Wadi; Bengaluru City",
        "departure_time": "08:05",
        "arrival_time": "23:45",
        "duration_minutes": 940,
        "fare": 980.0,
        "service_status": "Delayed",
        "comfort_score": 78,
        "booking_url": "https://www.irctc.co.in/nget/train-search",
    },
    {
        "mode": "Bus",
        "operator_name": "Orange Tours & Travels",
        "service_number": "OTT-914",
        "origin_city": "Pune",
        "destination_city": "Bengaluru",
        "stops": "Pune Swargate; Satara; Kolhapur; Hubballi; Bengaluru",
        "departure_time": "13:00",
        "arrival_time": "04:30",
        "duration_minutes": 930,
        "fare": 1650.0,
        "service_status": "On Time",
        "comfort_score": 72,
        "booking_url": "https://www.redbus.in",
    },
    {
        "mode": "Flight",
        "operator_name": "Air India Express",
        "service_number": "IX-1084",
        "origin_city": "Pune",
        "destination_city": "Bengaluru",
        "stops": "PNQ Pune -> BLR Bengaluru",
        "departure_time": "13:15",
        "arrival_time": "14:55",
        "duration_minutes": 100,
        "fare": 3850.0,
        "service_status": "On Time",
        "comfort_score": 83,
        "booking_url": "https://www.airindia.com",
    },
    {
        "mode": "Train",
        "operator_name": "Shatabdi Express",
        "service_number": "12007",
        "origin_city": "Chennai",
        "destination_city": "Bengaluru",
        "stops": "Chennai Central; Katpadi; Jolarpettai; Bengaluru City",
        "departure_time": "06:00",
        "arrival_time": "11:00",
        "duration_minutes": 300,
        "fare": 920.0,
        "service_status": "On Time",
        "comfort_score": 88,
        "booking_url": "https://www.irctc.co.in/nget/train-search",
    },
    {
        "mode": "Bus",
        "operator_name": "KSRTC Airavat Club Class",
        "service_number": "KA-305",
        "origin_city": "Bengaluru",
        "destination_city": "Hyderabad",
        "stops": "Bengaluru Majestic; Kurnool; Hyderabad MGBS",
        "departure_time": "15:30",
        "arrival_time": "01:00",
        "duration_minutes": 570,
        "fare": 1250.0,
        "service_status": "On Time",
        "comfort_score": 77,
        "booking_url": "https://www.redbus.in",
    },
    {
        "mode": "Flight",
        "operator_name": "IndiGo Domestic",
        "service_number": "6E-741",
        "origin_city": "Bengaluru",
        "destination_city": "Delhi",
        "stops": "BLR Bengaluru -> DEL New Delhi T3",
        "departure_time": "16:00",
        "arrival_time": "18:45",
        "duration_minutes": 165,
        "fare": 5400.0,
        "service_status": "On Time",
        "comfort_score": 84,
        "booking_url": "https://www.goindigo.in",
    },
    {
        "mode": "Train",
        "operator_name": "Rajdhani Express",
        "service_number": "12951",
        "origin_city": "Mumbai",
        "destination_city": "Delhi",
        "stops": "Mumbai Central; Surat; Vadodara; Kota; New Delhi",
        "departure_time": "17:00",
        "arrival_time": "08:30",
        "duration_minutes": 930,
        "fare": 2950.0,
        "service_status": "Suspended",
        "comfort_score": 91,
        "booking_url": "https://www.irctc.co.in/nget/train-search",
    },
    {
        "mode": "Train",
        "operator_name": "Narasapur Vande Bharat Express",
        "service_number": "20677",
        "origin_city": "Tirupati",
        "destination_city": "Vijayawada",
        "stops": "Tirupati; Renigunta; Gudur; Nellore; Ongole; Tenali; Vijayawada Jn",
        "departure_time": "09:15",
        "arrival_time": "13:45",
        "duration_minutes": 270,
        "fare": 1080.0,
        "service_status": "On Time",
        "comfort_score": 92,
        "booking_url": "https://www.irctc.co.in/nget/train-search",
    },
    {
        "mode": "Bus",
        "operator_name": "APSRTC Super Luxury / Amaravati",
        "service_number": "AP-702",
        "origin_city": "Tirupati",
        "destination_city": "Vijayawada",
        "stops": "Tirupati Central Bus Stand; Naidupeta; Nellore; Ongole; Vijayawada PNBS",
        "departure_time": "09:30",
        "arrival_time": "16:30",
        "duration_minutes": 420,
        "fare": 720.0,
        "service_status": "On Time",
        "comfort_score": 76,
        "booking_url": "https://www.redbus.in",
    },
    {
        "mode": "Flight",
        "operator_name": "IndiGo / Air India Express",
        "service_number": "6E-7142",
        "origin_city": "Tirupati",
        "destination_city": "Vijayawada",
        "stops": "TIR Tirupati -> VGA Vijayawada",
        "departure_time": "11:10",
        "arrival_time": "12:20",
        "duration_minutes": 70,
        "fare": 3953.0,
        "service_status": "On Time",
        "comfort_score": 84,
        "booking_url": "https://www.goindigo.in",
    },
]


def seed_sample_alerts(db: Session) -> int:
    """Seed clearly labeled sample travel alerts into SQLite if none exist yet."""
    if db.query(TravelAlert).count() > 0:
        return 0
    for item in SAMPLE_TRAVEL_ALERTS:
        db.add(TravelAlert(**item))
    db.commit()
    logger.info("Seeded %d sample travel alerts.", len(SAMPLE_TRAVEL_ALERTS))
    return len(SAMPLE_TRAVEL_ALERTS)


def seed_sample_schedules(db: Session) -> int:
    """Replace any legacy foreign sample rows and seed Indian transport schedules if empty."""
    foreign_keywords = ("Amtrak", "FlixBus", "Greyhound", "JetBlue", "Delta", "United")
    removed = 0
    for row in db.query(TransportSchedule).all():
        if any(k.lower() in row.operator_name.lower() for k in foreign_keywords):
            db.delete(row)
            removed += 1
    if removed:
        db.commit()
    if db.query(TransportSchedule).count() > 0:
        return 0
    for item in SAMPLE_TRANSPORT_SCHEDULES:
        db.add(
            TransportSchedule(
                **item,
                availability_note="Check live availability on Indian booking portal",
                data_source="Indian Transport Dataset",
                is_sample_data=True,
            )
        )
    db.commit()
    logger.info("Seeded %d Indian transport schedules.", len(SAMPLE_TRANSPORT_SCHEDULES))
    return len(SAMPLE_TRANSPORT_SCHEDULES)


def seed_initial_admin(db: Session) -> bool:
    """Create the initial admin account from environment variables if configured.

    Returns True if an admin was created, False otherwise.
    """
    settings = get_settings()
    username = settings.ADMIN_USERNAME.strip().lower()
    email = settings.ADMIN_EMAIL.strip().lower()
    password = settings.ADMIN_PASSWORD

    if not username or not email or not password:
        logger.info("Admin seed skipped: ADMIN_USERNAME, ADMIN_EMAIL, or ADMIN_PASSWORD not configured.")
        return False

    existing = (
        db.query(Admin)
        .filter(or_(Admin.email == email, Admin.username == username))
        .first()
    )
    if existing:
        logger.info("Initial admin already exists; skipping creation.")
        return False

    admin = Admin(
        username=username,
        email=email,
        hashed_password=hash_password(password),
    )
    db.add(admin)
    db.commit()
    logger.info("Initial administrator account seeded for '%s'.", username)
    return True


def run_seed() -> None:
    """Initialize database tables and seed initial admin from environment variables."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    Base.metadata.create_all(bind=engine)
    ensure_sqlite_schema(engine)
    db = SessionLocal()
    try:
        seed_sample_alerts(db)
        seed_sample_schedules(db)
        created = seed_initial_admin(db)
        if not created:
            settings = get_settings()
            if not (settings.ADMIN_USERNAME and settings.ADMIN_EMAIL and settings.ADMIN_PASSWORD):
                print(
                    "No admin created. Set ADMIN_USERNAME, ADMIN_EMAIL, and ADMIN_PASSWORD in your environment or .env file."
                )
            else:
                print("Administrator account already exists.")
        else:
            print("Initial administrator account created successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
