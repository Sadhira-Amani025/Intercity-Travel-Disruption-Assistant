from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from app.database.connection import Base


class ChatSession(Base):
    """Persistent AI Recovery Assistant session linked to an authenticated user and optional saved search."""

    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    search_id = Column(
        Integer,
        ForeignKey("disruption_searches.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    title = Column(String(200), nullable=False, default="Travel Recovery Conversation")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    messages = relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.id.asc()",
    )
    context = relationship(
        "ConversationContext",
        back_populates="session",
        uselist=False,
        cascade="all, delete-orphan",
    )


class ChatMessage(Base):
    """Individual user or assistant message in a persistent chat session."""

    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer,
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(String(20), nullable=False)  # "user" or "assistant"
    content = Column(Text, nullable=False)
    routes_json = Column(Text, nullable=True)  # Serialized route cards rendered inside message
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    session = relationship("ChatSession", back_populates="messages")


class ConversationContext(Base):
    """Structured state & currently displayed routes for an active chat session."""

    __tablename__ = "conversation_context"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer,
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    selected_search_id = Column(Integer, nullable=True)
    source = Column(String(120), nullable=True)
    destination = Column(String(120), nullable=True)
    travel_date = Column(String(20), nullable=True)
    train_number = Column(String(60), nullable=True)
    disruption_status = Column(String(40), nullable=True)
    delay_minutes = Column(Integer, nullable=False, default=0)
    last_transport_filter = Column(String(40), nullable=True)
    pending_clarification = Column(String(80), nullable=True)
    selected_route_id = Column(String(120), nullable=True)
    max_budget = Column(Float, nullable=True)
    arrive_by_time = Column(String(20), nullable=True)
    departure_preference = Column(String(40), nullable=True)
    all_routes_json = Column(Text, nullable=True)
    current_routes_json = Column(Text, nullable=True)
    rejected_routes_json = Column(Text, nullable=True)
    explanations_json = Column(Text, nullable=True)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    session = relationship("ChatSession", back_populates="context")
