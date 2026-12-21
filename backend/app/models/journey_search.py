from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, func

from app.database.connection import Base


class JourneySearch(Base):
    """Stores a traveler's booked-train recovery search and its ranked alternative routes."""

    __tablename__ = "journey_searches"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    train_number = Column(String(60), nullable=False, index=True)
    train_name = Column(String(140), nullable=True)
    from_station = Column(String(120), nullable=False)
    to_station = Column(String(120), nullable=False)
    journey_date = Column(String(20), nullable=False)
    scheduled_departure = Column(String(16), nullable=False)
    expected_departure = Column(String(16), nullable=True)
    scheduled_arrival = Column(String(16), nullable=True)
    reported_status = Column(String(40), nullable=False, default="Delayed")
    selected_modes_json = Column(Text, nullable=False)
    max_budget = Column(Float, nullable=True)
    preferred_departure_time = Column(String(16), nullable=True)
    max_duration_minutes = Column(Integer, nullable=True)
    disruption_analysis_json = Column(Text, nullable=False)
    results_json = Column(Text, nullable=False)
    total_results = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
