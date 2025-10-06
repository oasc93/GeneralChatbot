from pydantic import BaseModel
from uuid import UUID
from datetime import datetime
from typing import Optional, List, Dict, Any, Literal


class ConversationCreateRequest(BaseModel):
    title: Optional[str] = None
    user_id: Optional[str] = None


class ConversationResponse(BaseModel):
    conversation_id: UUID
    title: Optional[str]
    created_at: datetime
    updated_at: Optional[datetime] = None
    message_count: Optional[int] = None
    last_message_preview: Optional[str] = None
    token_count_estimate: Optional[int] = None


class ConversationUpdateRequest(BaseModel):
    title: str


class ChatRequest(BaseModel):
    query: str
    conversation_id: Optional[UUID] = None
    user_id: str


class ChatResponse(BaseModel):
    response: str
    message_id: UUID
    conversation_id: UUID
    sequence_number: int


class HealthCheckDetail(BaseModel):
    status: Literal["healthy", "degraded", "unhealthy"]
    latency_ms: int
    details: Dict[str, Any]


class HealthCheckResponse(BaseModel):
    status: Literal["healthy", "degraded", "unhealthy"]
    timestamp: datetime
    version: str
    checks: Dict[str, HealthCheckDetail]
    summary: Dict[str, Any]


class MessageResponse(BaseModel):
    id: UUID
    role: Literal["user", "assistant", "system"]
    content: str
    created_at: datetime
    sequence_number: int
    token_count: Optional[int] = None


class ConversationWithMessagesResponse(BaseModel):
    conversation_id: UUID
    title: Optional[str]
    created_at: datetime
    updated_at: datetime
    message_count: int
    messages: List[MessageResponse]
    total_tokens: Optional[int] = None
