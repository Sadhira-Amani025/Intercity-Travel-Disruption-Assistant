from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import relationship

from app.database.connection import Base


class Disruption(Base):
    """Disruption report filed by an authenticated user for one of their trips."""

    __tablename__ = "disruptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    disruption_type = Column(String(40), nullable=False)
    severity = Column(String(20), nullable=False, default="Medium")
    delay_minutes = Column(Integer, nullable=True)
    description = Column(String(600), nullable=False, default="")
    status = Column(String(30), nullable=False, default="Active")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    trip = relationship("Trip", back_populates="disruptions")
    recovery_plans = relationship("RecoveryPlan", back_populates="disruption")
