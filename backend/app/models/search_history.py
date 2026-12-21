from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from app.database.connection import Base


class DisruptionSearch(Base):
    """Saved train disruption search initiated by an authenticated user."""

    __tablename__ = "disruption_searches"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    train_number = Column(String(60), nullable=False, index=True)
    train_name = Column(String(140), nullable=True)
    source = Column(String(120), nullable=False)
    destination = Column(String(120), nullable=False)
    journey_date = Column(String(20), nullable=False)
    disruption_status = Column(String(40), nullable=False, default="Delayed")
    selected_transport_modes = Column(Text, nullable=False)
    scheduled_departure = Column(String(16), nullable=True)
    expected_departure = Column(String(16), nullable=True)
    delay_minutes = Column(Integer, nullable=False, default=0)
    max_budget = Column(Float, nullable=True)
    preferred_departure_time = Column(String(16), nullable=True)
    max_duration_minutes = Column(Integer, nullable=True)
    dedupe_signature = Column(String(128), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    alternative_routes = relationship(
        "AlternativeRoute",
        back_populates="search",
        cascade="all, delete-orphan",
        order_by="AlternativeRoute.id.asc()",
    )


class AlternativeRoute(Base):
    """Saved alternative route option linked to a DisruptionSearch record."""

    __tablename__ = "alternative_routes"

    id = Column(Integer, primary_key=True, index=True)
    search_id = Column(
        Integer,
        ForeignKey("disruption_searches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    transport_mode = Column(String(60), nullable=False)
    service_name = Column(String(200), nullable=False)
    source = Column(String(120), nullable=False)
    destination = Column(String(120), nullable=False)
    intermediate_stops = Column(String(400), nullable=True)
    departure_time = Column(String(60), nullable=False)
    arrival_time = Column(String(60), nullable=False)
    journey_duration = Column(Integer, nullable=False)
    estimated_fare = Column(Float, nullable=False)
    number_of_transfers = Column(Integer, nullable=False, default=0)
    availability_status = Column(String(180), nullable=False)
    booking_url = Column(String(300), nullable=False)
    route_category = Column(String(40), nullable=True)
    service_number = Column(String(80), nullable=True)
    transfer_details = Column(String(200), nullable=True)
    booking_links_json = Column(Text, nullable=True)
    segments_json = Column(Text, nullable=True)
    ai_explanation = Column(String(600), nullable=True)

    search = relationship("DisruptionSearch", back_populates="alternative_routes")
