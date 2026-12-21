from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, func

from app.database.connection import Base


class TransportSchedule(Base):
    """Managed transport schedule record stored in SQLite (sample dataset or future API feed)."""

    __tablename__ = "transport_schedules"

    id = Column(Integer, primary_key=True, index=True)
    mode = Column(String(20), nullable=False, index=True)
    operator_name = Column(String(120), nullable=False)
    service_number = Column(String(60), nullable=False)
    origin_city = Column(String(120), nullable=False, index=True)
    destination_city = Column(String(120), nullable=False, index=True)
    stops = Column(String(400), nullable=True)
    departure_time = Column(String(16), nullable=False)
    arrival_time = Column(String(16), nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    fare = Column(Float, nullable=False)
    service_status = Column(String(30), nullable=False, default="On Time", index=True)
    comfort_score = Column(Integer, nullable=False, default=75)
    availability_note = Column(
        String(180),
        nullable=False,
        default="Unverified — Sample Schedule (Check official booking site)",
    )
    booking_url = Column(String(300), nullable=False)
    data_source = Column(String(100), nullable=False, default="Sample Transport Dataset")
    is_sample_data = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
