from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from uuid import UUID

from ..database.models import Message


async def create_message(
    conversation_id: UUID, role: str, content: str, db: AsyncSession
) -> Message:
    """Create a new message record"""
    sequence_number = await get_next_sequence_number(conversation_id, db)

    message = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        sequence_number=sequence_number,
    )

    db.add(message)
    await db.commit()
    await db.refresh(message)

    return message


async def get_next_sequence_number(conversation_id: UUID, db: AsyncSession) -> int:
    """Get the next sequence number for a conversation"""
    result = await db.execute(
        select(func.coalesce(func.max(Message.sequence_number), 0) + 1).where(
            Message.conversation_id == conversation_id
        )
    )
    return result.scalar()


async def get_conversation_messages(
    conversation_id: UUID, db: AsyncSession
) -> list[Message]:
    """Retrieve all messages for a conversation ordered by sequence"""
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.sequence_number)
    )
    return result.scalars().all()
