from sqlalchemy import (
    Column,
    String,
    Text,
    Integer,
    Boolean,
    DateTime,
    ForeignKey,
    CheckConstraint,
    Index,
    Float,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import uuid

Base = declarative_base()


class Conversation(Base):
    __tablename__ = "general_conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, unique=True, default=uuid.uuid4)
    user_id = Column(String(255), nullable=True, index=True)
    title = Column(String(500), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.timezone("UTC", func.now()),
        index=True,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.timezone("UTC", func.now()),
        onupdate=func.timezone("UTC", func.now()),
        index=True,
    )
    is_active = Column(Boolean, default=True, index=True)

    message_count = Column(Integer, default=0)
    last_message_preview = Column(Text, nullable=True)
    token_count_estimate = Column(Integer, default=0)

    extra_data = Column(JSONB, default={})

    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.sequence_number",
    )
    traces = relationship(
        "Trace", back_populates="conversation", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("idx_user_active_updated", "user_id", "is_active", "updated_at"),
        Index("idx_user_created", "user_id", "created_at"),
        Index("idx_active_updated", "is_active", "updated_at"),
        Index("idx_conversation_id_unique", "id", unique=True),
    )


class Message(Base):
    __tablename__ = "general_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("general_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(String(20), nullable=False, index=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    sequence_number = Column(Integer, nullable=False)

    token_count = Column(Integer, nullable=True)
    content_length = Column(Integer, nullable=True)

    extra_data = Column(JSONB, default={})

    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant', 'system')", name="check_role"),
        Index("idx_conv_sequence", "conversation_id", "sequence_number"),
        Index("idx_conv_created_desc", "conversation_id", "created_at"),
        Index("idx_conv_role", "conversation_id", "role"),
    )

    conversation = relationship("Conversation", back_populates="messages")
    traces = relationship(
        "Trace", back_populates="message", cascade="all, delete-orphan"
    )


class Trace(Base):
    __tablename__ = "general_traces"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("general_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    message_id = Column(
        UUID(as_uuid=True),
        ForeignKey("general_messages.id", ondelete="CASCADE"),
        nullable=False,
    )

    user_message = Column(Text, nullable=False)
    system_prompt = Column(Text, nullable=True)

    ai_model = Column(String(100), nullable=False)

    ai_response = Column(Text, nullable=False)

    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)

    response_time_ms = Column(Integer, nullable=True)
    context_size = Column(Integer, nullable=True)
    memory_retrieved = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    request_id = Column(String(100), nullable=True)
    error_message = Column(Text, nullable=True)
    extra_data = Column(JSONB, default={})

    conversation = relationship("Conversation", back_populates="traces")
    message = relationship("Message", back_populates="traces")


class TokenUsage(Base):
    """Track token usage and costs for monitoring and billing"""

    __tablename__ = "token_usage"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("general_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_message_id = Column(
        UUID(as_uuid=True),
        ForeignKey("general_messages.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    assistant_message_id = Column(
        UUID(as_uuid=True),
        ForeignKey("general_messages.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    user_id = Column(String(255), nullable=True, index=True)

    input_tokens = Column(Integer, nullable=False)
    output_tokens = Column(Integer, nullable=False)
    total_tokens = Column(Integer, nullable=False)

    input_cost = Column(Float, nullable=False)
    output_cost = Column(Float, nullable=False)  #
    total_cost = Column(Float, nullable=False)

    model_used = Column(String(100), nullable=False, default="gemini-2.5-flash-lite")
    is_estimated = Column(Boolean, default=False)
    counting_method = Column(String(50), nullable=True)

    response_time_ms = Column(Integer, nullable=True)
    context_size = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    extra_data = Column(JSONB, default={})

    __table_args__ = (
        Index("idx_user_date", "user_id", "created_at"),
        Index("idx_conversation_date", "conversation_id", "created_at"),
        Index("idx_cost_tracking", "user_id", "total_cost", "created_at"),
        Index("idx_token_usage", "user_id", "total_tokens", "created_at"),
        Index("idx_message_costs", "user_message_id", "assistant_message_id"),
    )

    conversation = relationship("Conversation", foreign_keys=[conversation_id])
    user_message = relationship("Message", foreign_keys=[user_message_id])
    assistant_message = relationship("Message", foreign_keys=[assistant_message_id])
