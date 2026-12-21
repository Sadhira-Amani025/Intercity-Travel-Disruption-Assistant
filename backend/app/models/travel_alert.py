from sqlalchemy import Boolean, Column, DateTime, Integer, String, func

from app.database.connection import Base


class TravelAlert(Base):
    """Sample corridor advisories stored in SQLite (clearly labeled as sample data)."""

    __tablename__ = "travel_alerts"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(160), nullable=False)
    message = Column(String(500), nullable=False)
    transport_type = Column(String(20), nullable=False)
    severity = Column(String(20), nullable=False)
    corridor = Column(String(160), nullable=False)
    source_label = Column(String(120), nullable=False, default="Sample Transport Data")
    is_sample_data = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
