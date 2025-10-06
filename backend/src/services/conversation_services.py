from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, desc
from sqlalchemy.orm import selectinload
from uuid import UUID
from typing import Optional, List
from datetime import datetime, timezone

from ..database.models import Conversation, Message
from ..models.schemas import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationWithMessagesResponse,
    MessageResponse,
)


async def create_conversation(
    request: ConversationCreateRequest, db: AsyncSession
) -> ConversationResponse:
    """Create a new conversation record"""
    title = request.title or "New Conversation"

    now_utc = datetime.now(timezone.utc)
    conversation = Conversation(
        user_id=request.user_id,
        title=title,
        is_active=True,
        created_at=now_utc,
        updated_at=now_utc,
    )

    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)

    return ConversationResponse(
        conversation_id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
    )


async def get_conversation(
    conversation_id: UUID, db: AsyncSession
) -> Optional[Conversation]:
    """Retrieve conversation by ID"""
    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.is_active
        )
    )
    return result.scalar_one_or_none()


async def update_conversation_title(
    conversation_id: UUID, title: str, db: AsyncSession
) -> bool:
    """Update conversation title"""
    result = await db.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(title=title, updated_at=datetime.now(timezone.utc))
    )
    await db.commit()
    return result.rowcount > 0


async def generate_ai_conversation_title(
    user_message: str, assistant_response: str = None, max_length: int = 60
) -> str:
    """
    Generate an AI-powered conversation title using Gemini.

    Args:
        user_message: The user's first message
        assistant_response: The assistant's response (optional, for better context)
        max_length: Maximum length of the title

    Returns:
        Generated title string
    """
    from ..config.ai import ai_platform
    import logging

    logger = logging.getLogger(__name__)

    try:
        if assistant_response:
            prompt = f"""Generate a short, descriptive title (maximum 8 words) for a conversation that starts with:

User: "{user_message[:300]}"
Assistant: "{assistant_response[:300]}"

Requirements:
- Be specific and descriptive
- Use title case
- Maximum 8 words
- No quotes around the title
- Capture the main topic or intent

Title:"""
        else:
            prompt = f"""Generate a short, descriptive title (maximum 8 words) for a conversation that starts with:

User: "{user_message[:300]}"

Requirements:
- Be specific and descriptive
- Use title case
- Maximum 8 words
- No quotes around the title
- Capture the main topic or intent

Title:"""

        title = await ai_platform.generate_simple(prompt, max_tokens=20)

        title = title.strip().strip("\"'").strip()

        if len(title) > max_length:
            title = title[:max_length].rsplit(" ", 1)[0]
            if not title.endswith("..."):
                title += "..."

        if len(title) < 3:
            title = user_message[:50] + ("..." if len(user_message) > 50 else "")

        logger.info(f"Generated AI title: {title}")
        return title

    except Exception as e:
        logger.warning(f"AI title generation failed: {e}, using message truncation")
        title = user_message[:50] + ("..." if len(user_message) > 50 else "")
        return title


async def update_conversation_title_with_ai(
    conversation_id: UUID, user_message: str, assistant_response: str, db: AsyncSession
) -> tuple[bool, str]:
    """
    Update conversation title using AI generation.

    Args:
        conversation_id: The conversation UUID
        user_message: User's first message
        assistant_response: Assistant's response
        db: Database session

    Returns:
        Tuple of (success: bool, generated_title: str)
    """
    import logging

    logger = logging.getLogger(__name__)

    try:
        title = await generate_ai_conversation_title(user_message, assistant_response)

        result = await db.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(title=title, updated_at=datetime.now(timezone.utc))
        )
        await db.commit()

        success = result.rowcount > 0
        logger.info(f"Updated conversation {conversation_id} with AI title: {title}")
        return success, title

    except Exception as e:
        logger.error(f"Failed to update conversation title with AI: {e}")
        return False, ""


async def list_conversations(
    user_id: str, db: AsyncSession, limit: int = 50, offset: int = 0
) -> List[ConversationResponse]:
    """List conversations for a user"""
    result = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == user_id, Conversation.is_active)
        .order_by(desc(Conversation.updated_at))
        .limit(limit)
        .offset(offset)
    )
    conversations = result.scalars().all()

    return [
        ConversationResponse(
            conversation_id=conv.id,
            title=conv.title,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=conv.message_count,
            last_message_preview=conv.last_message_preview,
        )
        for conv in conversations
    ]


async def delete_conversation(conversation_id: UUID, db: AsyncSession) -> bool:
    """Soft delete conversation by setting is_active to False"""
    result = await db.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(is_active=False)
    )
    await db.commit()
    return result.rowcount > 0


async def get_conversation_details(
    conversation_id: UUID, db: AsyncSession
) -> Optional[ConversationResponse]:
    """Get basic conversation information (for rename endpoint)"""
    conversation = await get_conversation(conversation_id, db)
    if not conversation:
        return None

    return ConversationResponse(
        conversation_id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=conversation.message_count,
        last_message_preview=conversation.last_message_preview,
        token_count_estimate=conversation.token_count_estimate,
    )


async def get_conversation_with_messages(
    conversation_id: UUID, db: AsyncSession, limit: int = 100, offset: int = 0
) -> Optional[ConversationWithMessagesResponse]:
    """Get conversation with all its messages (paginated)"""

    conversation_result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.is_active
        )
    )
    conversation = conversation_result.scalar_one_or_none()

    if not conversation:
        return None

    messages_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.sequence_number)
        .limit(limit)
        .offset(offset)
    )
    messages = messages_result.scalars().all()

    message_responses = [
        MessageResponse(
            id=msg.id,
            role=msg.role,
            content=msg.content,
            created_at=msg.created_at,
            sequence_number=msg.sequence_number,
            token_count=msg.token_count,
        )
        for msg in messages
    ]

    total_tokens = (
        sum(msg.token_count for msg in message_responses if msg.token_count is not None)
        or None
    )

    return ConversationWithMessagesResponse(
        conversation_id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=conversation.message_count,
        messages=message_responses,
        total_tokens=total_tokens,
    )
