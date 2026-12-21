from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import relationship

from app.database.connection import Base


class Trip(Base):
    """Scheduled intercity journey belonging to an authenticated user."""

    __tablename__ = "trips"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    source = Column(String(120), nullable=False)
    destination = Column(String(120), nullable=False)
    travel_datetime = Column(DateTime, nullable=False)
    transport_type = Column(String(20), nullable=False)
    passenger_count = Column(Integer, nullable=False, default=1)
    budget = Column(Float, nullable=False, default=100.0)
    carrier_name = Column(String(100), nullable=True)
    status = Column(String(30), nullable=False, default="Scheduled")
    notes = Column(String(400), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    disruptions = relationship("Disruption", back_populates="trip", cascade="all, delete-orphan")
    recovery_plans = relationship("RecoveryPlan", back_populates="trip", cascade="all, delete-orphan")
