from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database.connection import Base, SessionLocal, engine, ensure_sqlite_schema
from app.database.seed import seed_initial_admin, seed_sample_alerts, seed_sample_schedules
from app.models import (  # noqa: F401
    admin,
    chat_assistant,
    disruption,
    journey_search,
    password_reset_otp,
    recovery_plan,
    search_history,
    transport_schedule,
    travel_alert,
    trip,
    user,
)
from app.routes import (
    admin_router,
    auth_router,
    dashboard_router,
    recovery_search_router,
    searches_router,
)

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Ensure SQLite schema exists and seed initial admin from env vars if provided."""
    Base.metadata.create_all(bind=engine)
    ensure_sqlite_schema(engine)
    db = SessionLocal()
    try:
        seed_sample_alerts(db)
        seed_sample_schedules(db)
        seed_initial_admin(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Module 1 API: Landing & Role-Based Authentication System for Intercity Travel Disruption Assistant.",
    lifespan=lifespan,
)

cors_origin_regex = (
    r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$"
    if settings.ENVIRONMENT.lower() == "development"
    else None
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(dashboard_router)
app.include_router(recovery_search_router)
app.include_router(searches_router)


@app.get("/api/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "module": "1", "service": settings.APP_NAME}
