from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.config import get_settings

settings = get_settings()

db_url = settings.resolved_database_url
connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}

engine = create_engine(
    db_url,
    connect_args=connect_args,
    future=True,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    future=True,
)

Base = declarative_base()

_SQLITE_MIGRATIONS: dict[str, list[tuple[str, str]]] = {
    "trips": [
        ("passenger_count", "INTEGER NOT NULL DEFAULT 1"),
        ("budget", "FLOAT NOT NULL DEFAULT 100.0"),
    ],
    "recovery_plans": [
        ("transport_combination", "VARCHAR(80)"),
        ("transfer_locations", "VARCHAR(240)"),
        ("connection_waiting_minutes", "INTEGER NOT NULL DEFAULT 0"),
        ("ranking_category", "VARCHAR(60)"),
        ("availability_status", "VARCHAR(180)"),
        ("booking_links_json", "TEXT"),
        ("legs_json", "TEXT"),
    ],
    "journey_searches": [
        ("expected_departure", "VARCHAR(16)"),
    ],
    "disruption_searches": [
        ("max_budget", "FLOAT"),
        ("preferred_departure_time", "VARCHAR(16)"),
        ("max_duration_minutes", "INTEGER"),
    ],
    "conversation_context": [
        ("selected_route_id", "VARCHAR(120)"),
        ("max_budget", "FLOAT"),
        ("arrive_by_time", "VARCHAR(20)"),
        ("departure_preference", "VARCHAR(40)"),
        ("rejected_routes_json", "TEXT"),
        ("explanations_json", "TEXT"),
    ],
}


def ensure_sqlite_schema(target_engine: Engine = engine) -> None:
    """Safely add newly introduced columns to existing SQLite tables without dropping data."""
    if not str(target_engine.url).startswith("sqlite"):
        return
    with target_engine.begin() as conn:
        for table_name, columns in _SQLITE_MIGRATIONS.items():
            existing_tables = {
                row[0]
                for row in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table'")
                ).fetchall()
            }
            if table_name not in existing_tables:
                continue
            existing_cols = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            }
            for col_name, col_def in columns:
                if col_name not in existing_cols:
                    conn.execute(
                        text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
                    )

        # Relax legacy NOT NULL constraint on journey_searches.scheduled_arrival if present
        js_cols = conn.execute(text("PRAGMA table_info(journey_searches)")).fetchall()
        sched_arr_col = next((c for c in js_cols if c[1] == "scheduled_arrival"), None)
        if sched_arr_col is not None and sched_arr_col[3] == 1:
            conn.execute(text("PRAGMA foreign_keys=OFF"))
            conn.execute(
                text(
                    """
                    CREATE TABLE journey_searches_new (
                        id INTEGER PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        train_number VARCHAR(60) NOT NULL,
                        train_name VARCHAR(140),
                        from_station VARCHAR(120) NOT NULL,
                        to_station VARCHAR(120) NOT NULL,
                        journey_date VARCHAR(20) NOT NULL,
                        scheduled_departure VARCHAR(16) NOT NULL,
                        expected_departure VARCHAR(16),
                        scheduled_arrival VARCHAR(16),
                        reported_status VARCHAR(40) NOT NULL DEFAULT 'Delayed',
                        selected_modes_json TEXT NOT NULL,
                        max_budget FLOAT,
                        preferred_departure_time VARCHAR(16),
                        max_duration_minutes INTEGER,
                        disruption_analysis_json TEXT NOT NULL,
                        results_json TEXT NOT NULL,
                        total_results INTEGER NOT NULL DEFAULT 0,
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO journey_searches_new (
                        id, user_id, train_number, train_name, from_station, to_station,
                        journey_date, scheduled_departure, expected_departure, scheduled_arrival,
                        reported_status, selected_modes_json, max_budget, preferred_departure_time,
                        max_duration_minutes, disruption_analysis_json, results_json, total_results, created_at
                    )
                    SELECT
                        id, user_id, train_number, train_name, from_station, to_station,
                        journey_date, scheduled_departure, expected_departure, scheduled_arrival,
                        reported_status, selected_modes_json, max_budget, preferred_departure_time,
                        max_duration_minutes, disruption_analysis_json, results_json, total_results, created_at
                    FROM journey_searches
                    """
                )
            )
            conn.execute(text("DROP TABLE journey_searches"))
            conn.execute(text("ALTER TABLE journey_searches_new RENAME TO journey_searches"))
            conn.execute(
                text("CREATE INDEX IF NOT EXISTS ix_journey_searches_id ON journey_searches (id)")
            )
            conn.execute(
                text("CREATE INDEX IF NOT EXISTS ix_journey_searches_user_id ON journey_searches (user_id)")
            )
            conn.execute(
                text("CREATE INDEX IF NOT EXISTS ix_journey_searches_train_number ON journey_searches (train_number)")
            )
            conn.execute(text("PRAGMA foreign_keys=ON"))


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
