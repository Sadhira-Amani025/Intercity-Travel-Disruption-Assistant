from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from app.database.connection import Base


class RecoveryPlan(Base):
    """Saved recovery option selected by an authenticated user."""

    __tablename__ = "recovery_plans"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    disruption_id = Column(
        Integer, ForeignKey("disruptions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source = Column(String(120), nullable=False)
    destination = Column(String(120), nullable=False)
    recommended_mode = Column(String(40), nullable=False)
    transport_combination = Column(String(80), nullable=True)
    operator_name = Column(String(160), nullable=False)
    route_summary = Column(String(300), nullable=False)
    departure_time = Column(String(60), nullable=False)
    arrival_time = Column(String(60), nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    estimated_cost = Column(Float, nullable=False)
    transfer_locations = Column(String(240), nullable=True)
    connection_waiting_minutes = Column(Integer, nullable=False, default=0)
    ranking_category = Column(String(60), nullable=True)
    availability_status = Column(String(180), nullable=True)
    booking_links_json = Column(Text, nullable=True)
    legs_json = Column(Text, nullable=True)
    feasibility_score = Column(Integer, nullable=False)
    ai_rationale = Column(String(600), nullable=False)
    data_source_label = Column(
        String(160),
        nullable=False,
        default="Sample Transport Dataset (Simulated Schedule)",
    )
    status = Column(String(30), nullable=False, default="Saved")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    trip = relationship("Trip", back_populates="recovery_plans")
    disruption = relationship("Disruption", back_populates="recovery_plans")
