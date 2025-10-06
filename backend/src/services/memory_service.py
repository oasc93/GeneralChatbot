from typing import List, Dict, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func, update, and_
from sqlalchemy.orm import selectinload
from datetime import datetime, timedelta, timezone
from uuid import UUID
import logging
import asyncio

from ..database.models import Conversation, Message, TokenUsage
from ..config.settings import get_settings
from .token_service import TokenCountingService

logger = logging.getLogger(__name__)


class ConversationMemoryService:
    """Service for managing conversation memory and context"""

    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self._sequence_cache = {}
        self.token_service = TokenCountingService()

    async def get_conversation_history(
        self,
        conversation_id: UUID,
        db: AsyncSession,
        limit: Optional[int] = None,
        include_system: bool = True,
    ) -> List[Dict[str, str]]:
        """
        Get conversation history formatted for Gemini API

        Args:
            conversation_id: The conversation UUID
            db: Database session
            limit: Max number of messages (uses settings default if None)
            include_system: Whether to include system messages

        Returns:
            List of messages in Gemini format: [{"role": "user", "parts": ["content"]}]
        """
        limit = limit or self.settings.max_conversation_history

        try:
            query = select(Message).where(Message.conversation_id == conversation_id)

            if not include_system:
                query = query.where(Message.role != "system")

            query = query.order_by(Message.sequence_number.asc()).limit(limit)

            result = await db.execute(query)
            messages = result.scalars().all()

            history = []
            for msg in messages:
                role = "model" if msg.role == "assistant" else msg.role
                history.append({"role": role, "parts": [msg.content]})

            logger.info(
                f"Retrieved {len(history)} messages for conversation {conversation_id}"
            )
            return history

        except Exception as e:
            logger.error(f"Error retrieving conversation history: {e}")
            return []

    async def get_recent_context(
        self, conversation_id: UUID, db: AsyncSession, max_tokens: Optional[int] = None
    ) -> List[Dict[str, str]]:
        """
        Get recent conversation context with token management

        Args:
            conversation_id: The conversation UUID
            db: Database session
            max_tokens: Maximum tokens to include (uses settings default if None)

        Returns:
            List of recent messages that fit within token limit
        """
        max_tokens = max_tokens or self.settings.max_conversation_tokens

        recent_limit = self.settings.recent_messages_priority

        query = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(desc(Message.sequence_number))
            .limit(recent_limit)
        )

        result = await db.execute(query)
        recent_messages = list(reversed(result.scalars().all()))

        context = []
        estimated_tokens = 0

        for msg in recent_messages:
            msg_tokens = len(msg.content.split()) * 1.3

            if estimated_tokens + msg_tokens > max_tokens and context:
                break

            role = "model" if msg.role == "assistant" else msg.role
            context.append({"role": role, "parts": [msg.content]})
            estimated_tokens += msg_tokens

        logger.info(
            f"Built context with {len(context)} messages (~{estimated_tokens:.0f} tokens)"
        )
        return context

    async def save_conversation_turn(
        self,
        conversation_id: UUID,
        user_message: str,
        assistant_response: str,
        db: AsyncSession,
    ) -> Tuple[Message, Message]:
        """
        Save a complete conversation turn (user message + assistant response)

        Args:
            conversation_id: The conversation UUID
            user_message: User's message content
            assistant_response: Assistant's response content
            db: Database session

        Returns:
            Tuple of (user_message_obj, assistant_message_obj)
        """
        try:
            user_seq = await self._get_next_sequence(conversation_id, db)
            assistant_seq = user_seq + 1

            user_token_data = await self.token_service.count_tokens_official(
                user_message
            )
            assistant_token_data = await self.token_service.count_tokens_official(
                assistant_response
            )

            user_msg = Message(
                conversation_id=conversation_id,
                role="user",
                content=user_message,
                sequence_number=user_seq,
                content_length=len(user_message),
                token_count=user_token_data["total_tokens"],
            )

            assistant_msg = Message(
                conversation_id=conversation_id,
                role="assistant",
                content=assistant_response,
                sequence_number=assistant_seq,
                content_length=len(assistant_response),
                token_count=assistant_token_data["total_tokens"],
            )

            db.add_all([user_msg, assistant_msg])
            await db.flush()

            await self._update_conversation_metadata(
                conversation_id, assistant_response, db
            )

            await db.commit()

            if conversation_id in self._sequence_cache:
                self._sequence_cache[conversation_id] = assistant_seq

            logger.info(f"Saved conversation turn for {conversation_id}")
            return user_msg, assistant_msg

        except Exception as e:
            await db.rollback()
            logger.error(f"Error saving conversation turn: {e}")
            raise

    async def save_conversation_turn_with_usage_tracking(
        self,
        conversation_id: UUID,
        user_message: str,
        assistant_response: str,
        input_tokens: int,
        output_tokens: int,
        response_time_ms: int,
        user_id: str,
        db: AsyncSession,
        token_metadata: Dict = None,
    ) -> Tuple[Message, Message, TokenUsage]:
        """
        Save conversation turn with comprehensive token usage tracking

        Args:
            conversation_id: The conversation UUID
            user_message: User's message content
            assistant_response: Assistant's response content
            input_tokens: Number of input tokens used
            output_tokens: Number of output tokens generated
            response_time_ms: Response time in milliseconds
            user_id: User identifier for cost tracking
            db: Database session
            token_metadata: Additional token counting metadata

        Returns:
            Tuple of (user_message_obj, assistant_message_obj, token_usage_obj)
        """
        try:
            user_msg, assistant_msg = await self.save_conversation_turn(
                conversation_id, user_message, assistant_response, db
            )

            cost_data = self.token_service.calculate_costs(input_tokens, output_tokens)

            token_usage = TokenUsage(
                conversation_id=conversation_id,
                user_message_id=user_msg.id,
                assistant_message_id=assistant_msg.id,
                user_id=user_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=cost_data["total_tokens"],
                input_cost=cost_data["input_cost"],
                output_cost=cost_data["output_cost"],
                total_cost=cost_data["total_cost"],
                model_used=cost_data["model"],
                is_estimated=token_metadata.get("is_estimated", False)
                if token_metadata
                else False,
                counting_method=token_metadata.get("method", "unknown")
                if token_metadata
                else "unknown",
                response_time_ms=response_time_ms,
                context_size=token_metadata.get("context_messages", 0)
                if token_metadata
                else 0,
                extra_data=token_metadata or {},
            )

            db.add(token_usage)
            await db.commit()

            logger.info(
                f"Saved conversation turn with usage tracking for {conversation_id}"
            )
            logger.info(
                f"Cost: ${cost_data['total_cost']:.6f} ({input_tokens} input + {output_tokens} output tokens)"
            )

            return user_msg, assistant_msg, token_usage

        except Exception as e:
            await db.rollback()
            logger.error(f"Error saving conversation turn with usage tracking: {e}")
            raise

    async def _get_next_sequence(self, conversation_id: UUID, db: AsyncSession) -> int:
        """Get the next sequence number for a message"""

        if conversation_id in self._sequence_cache:
            self._sequence_cache[conversation_id] += 1
            return self._sequence_cache[conversation_id]

        query = select(func.coalesce(func.max(Message.sequence_number), 0)).where(
            Message.conversation_id == conversation_id
        )
        result = await db.execute(query)
        max_sequence = result.scalar()

        next_sequence = max_sequence + 1
        self._sequence_cache[conversation_id] = next_sequence
        return next_sequence

    async def _update_conversation_metadata(
        self, conversation_id: UUID, last_message: str, db: AsyncSession
    ):
        """Update conversation metadata after new messages"""

        preview = (
            last_message[:200] + "..." if len(last_message) > 200 else last_message
        )

        update_query = (
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(
                updated_at=datetime.now(timezone.utc),
                message_count=Conversation.message_count + 2,
                last_message_preview=preview,
            )
        )

        await db.execute(update_query)

    def _estimate_tokens(self, text: str) -> int:
        """Rough token estimation for text"""
        return int(len(text.split()) * 1.3)

    async def get_conversation_stats(
        self, conversation_id: UUID, db: AsyncSession
    ) -> Dict:
        """Get conversation statistics"""

        try:
            query = select(
                func.count(Message.id).label("total_messages"),
                func.count(Message.id)
                .filter(Message.role == "user")
                .label("user_messages"),
                func.count(Message.id)
                .filter(Message.role == "assistant")
                .label("assistant_messages"),
                func.min(Message.created_at).label("first_message"),
                func.max(Message.created_at).label("last_message"),
                func.avg(Message.content_length).label("avg_length"),
                func.sum(Message.token_count).label("total_tokens"),
            ).where(Message.conversation_id == conversation_id)

            result = await db.execute(query)
            stats = result.one()

            return {
                "conversation_id": str(conversation_id),
                "total_messages": stats.total_messages or 0,
                "user_messages": stats.user_messages or 0,
                "assistant_messages": stats.assistant_messages or 0,
                "first_message": stats.first_message.isoformat()
                if stats.first_message
                else None,
                "last_message": stats.last_message.isoformat()
                if stats.last_message
                else None,
                "avg_message_length": round(float(stats.avg_length), 2)
                if stats.avg_length
                else 0.0,
                "total_tokens": stats.total_tokens or 0,
                "conversation_duration": str(stats.last_message - stats.first_message)
                if stats.first_message and stats.last_message
                else None,
            }

        except Exception as e:
            logger.error(f"Error getting conversation stats: {e}")
            return {"conversation_id": str(conversation_id), "error": str(e)}

    async def cleanup_old_conversations(
        self, db: AsyncSession, days_old: int = 30, dry_run: bool = True
    ) -> Dict:
        """Clean up old inactive conversations"""

        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_old)

        query = select(Conversation).where(
            and_(Conversation.is_active == False, Conversation.updated_at < cutoff_date)
        )

        result = await db.execute(query)
        old_conversations = result.scalars().all()

        if dry_run:
            return {
                "dry_run": True,
                "conversations_found": len(old_conversations),
                "cutoff_date": cutoff_date.isoformat(),
            }

        deleted_count = 0
        for conv in old_conversations:
            await db.delete(conv)
            deleted_count += 1

        await db.commit()

        return {
            "dry_run": False,
            "conversations_deleted": deleted_count,
            "cutoff_date": cutoff_date.isoformat(),
        }

    async def search_conversations(
        self, user_id: str, query: str, db: AsyncSession, limit: int = 20
    ) -> List[Dict]:
        """Search conversations by content (basic text search)"""

        search_query = (
            select(Conversation)
            .join(Message)
            .where(
                and_(
                    Conversation.user_id == user_id, Message.content.ilike(f"%{query}%")
                )
            )
            .distinct()
            .order_by(desc(Conversation.updated_at))
            .limit(limit)
        )

        result = await db.execute(search_query)
        conversations = result.scalars().all()

        return [
            {
                "id": str(conv.id),
                "title": conv.title,
                "updated_at": conv.updated_at.isoformat(),
                "message_count": conv.message_count,
                "last_message_preview": conv.last_message_preview,
            }
            for conv in conversations
        ]

    async def get_user_usage_stats(
        self, user_id: str, db: AsyncSession, days: int = 30
    ) -> Dict:
        """Get comprehensive user token usage and cost statistics"""

        try:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)

            stmt = select(
                func.sum(TokenUsage.input_tokens).label("total_input_tokens"),
                func.sum(TokenUsage.output_tokens).label("total_output_tokens"),
                func.sum(TokenUsage.total_tokens).label("total_tokens"),
                func.sum(TokenUsage.total_cost).label("total_cost"),
                func.count(TokenUsage.id).label("total_requests"),
                func.avg(TokenUsage.response_time_ms).label("avg_response_time"),
                func.count(func.distinct(TokenUsage.conversation_id)).label(
                    "unique_conversations"
                ),
            ).where(
                and_(TokenUsage.user_id == user_id, TokenUsage.created_at > cutoff_date)
            )

            result = await db.execute(stmt)
            stats = result.one()

            return {
                "user_id": user_id,
                "period_days": days,
                "cutoff_date": cutoff_date.isoformat(),
                "total_input_tokens": stats.total_input_tokens or 0,
                "total_output_tokens": stats.total_output_tokens or 0,
                "total_tokens": stats.total_tokens or 0,
                "total_cost": round(float(stats.total_cost or 0), 6),
                "total_requests": stats.total_requests or 0,
                "unique_conversations": stats.unique_conversations or 0,
                "avg_response_time_ms": round(float(stats.avg_response_time or 0), 2),
                "avg_cost_per_request": round(
                    float(stats.total_cost or 0) / max(1, stats.total_requests or 1), 6
                ),
                "avg_tokens_per_request": round(
                    float(stats.total_tokens or 0) / max(1, stats.total_requests or 1),
                    2,
                ),
            }

        except Exception as e:
            logger.error(f"Error getting user usage stats: {e}")
            return {
                "user_id": user_id,
                "period_days": days,
                "error": str(e),
                "total_cost": 0.0,
                "total_tokens": 0,
            }

    async def get_conversation_usage_stats(
        self, conversation_id: UUID, db: AsyncSession
    ) -> Dict:
        """Get token usage statistics for a specific conversation"""

        try:
            stmt = select(
                func.sum(TokenUsage.input_tokens).label("total_input_tokens"),
                func.sum(TokenUsage.output_tokens).label("total_output_tokens"),
                func.sum(TokenUsage.total_tokens).label("total_tokens"),
                func.sum(TokenUsage.total_cost).label("total_cost"),
                func.count(TokenUsage.id).label("total_requests"),
                func.avg(TokenUsage.response_time_ms).label("avg_response_time"),
                func.min(TokenUsage.created_at).label("first_request"),
                func.max(TokenUsage.created_at).label("last_request"),
            ).where(TokenUsage.conversation_id == conversation_id)

            result = await db.execute(stmt)
            stats = result.one()

            return {
                "conversation_id": str(conversation_id),
                "total_input_tokens": stats.total_input_tokens or 0,
                "total_output_tokens": stats.total_output_tokens or 0,
                "total_tokens": stats.total_tokens or 0,
                "total_cost": round(float(stats.total_cost or 0), 6),
                "total_requests": stats.total_requests or 0,
                "avg_response_time_ms": round(float(stats.avg_response_time or 0), 2),
                "first_request": stats.first_request.isoformat()
                if stats.first_request
                else None,
                "last_request": stats.last_request.isoformat()
                if stats.last_request
                else None,
                "conversation_duration": str(stats.last_request - stats.first_request)
                if stats.first_request and stats.last_request
                else None,
            }

        except Exception as e:
            logger.error(f"Error getting conversation usage stats: {e}")
            return {
                "conversation_id": str(conversation_id),
                "error": str(e),
                "total_cost": 0.0,
                "total_tokens": 0,
            }

    async def get_usage_trends(
        self, user_id: str, db: AsyncSession, days: int = 7
    ) -> Dict:
        """Get daily usage trends for a user"""

        try:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)

            stmt = (
                select(
                    func.date(TokenUsage.created_at).label("date"),
                    func.sum(TokenUsage.total_tokens).label("daily_tokens"),
                    func.sum(TokenUsage.total_cost).label("daily_cost"),
                    func.count(TokenUsage.id).label("daily_requests"),
                )
                .where(
                    and_(
                        TokenUsage.user_id == user_id,
                        TokenUsage.created_at > cutoff_date,
                    )
                )
                .group_by(func.date(TokenUsage.created_at))
                .order_by(func.date(TokenUsage.created_at))
            )

            result = await db.execute(stmt)
            daily_stats = result.fetchall()

            trends = []
            for row in daily_stats:
                trends.append(
                    {
                        "date": row.date.isoformat(),
                        "tokens": row.daily_tokens or 0,
                        "cost": round(float(row.daily_cost or 0), 6),
                        "requests": row.daily_requests or 0,
                    }
                )

            return {
                "user_id": user_id,
                "period_days": days,
                "daily_trends": trends,
                "total_days_with_activity": len(trends),
            }

        except Exception as e:
            logger.error(f"Error getting usage trends: {e}")
            return {
                "user_id": user_id,
                "period_days": days,
                "error": str(e),
                "daily_trends": [],
            }

    async def stream_chat_with_memory(
        self,
        conversation_id: UUID,
        user_message: str,
        db: AsyncSession,
        user_id: str = "unknown",
    ):
        """
        Stream chat response with conversation memory and save the complete conversation turn

        Args:
            conversation_id: The conversation UUID
            user_message: User's message
            db: Database session
            user_id: User identifier

        Yields:
            Response chunks as they become available
        """
        from ..config.ai import ai_platform

        try:
            start_time = asyncio.get_event_loop().time()
            full_response = ""

            history = await self.get_recent_context(conversation_id, db)

            async for chunk in ai_platform.stream_chat_with_history(
                user_message, history
            ):
                full_response += chunk
                yield chunk

            end_time = asyncio.get_event_loop().time()
            response_time_ms = int((end_time - start_time) * 1000)

            try:
                input_content = []
                if history:
                    input_content.extend(history)
                input_content.append({"role": "user", "parts": [user_message]})

                input_token_result = await self.token_service.count_tokens_official(
                    input_content
                )
                output_token_result = await self.token_service.count_tokens_official(
                    full_response
                )

                input_tokens = input_token_result.get("total_tokens", 0)
                output_tokens = output_token_result.get("total_tokens", 0)

                (
                    user_msg,
                    assistant_msg,
                    token_usage,
                ) = await self.save_conversation_turn_with_usage_tracking(
                    conversation_id=conversation_id,
                    user_message=user_message,
                    assistant_response=full_response,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    response_time_ms=response_time_ms,
                    user_id=user_id,
                    db=db,
                    token_metadata={
                        "input_method": input_token_result.get("method", "unknown"),
                        "output_method": output_token_result.get("method", "unknown"),
                        "is_estimated": input_token_result.get("is_estimate", True)
                        or output_token_result.get("is_estimate", True),
                        "model": "gemini-2.5-flash-lite",
                        "context_messages": len(history) if history else 0,
                        "streaming": True,
                    },
                )

                logger.info(
                    f"Completed streaming chat for conversation {conversation_id}"
                )
                logger.info(
                    f"Token usage: {input_tokens} input + {output_tokens} output = {input_tokens + output_tokens} total"
                )

            except Exception as token_error:
                logger.warning(f"Token tracking failed during streaming: {token_error}")
                user_msg, assistant_msg = await self.save_conversation_turn(
                    conversation_id=conversation_id,
                    user_message=user_message,
                    assistant_response=full_response,
                    db=db,
                )

        except Exception as e:
            logger.error(f"Error in streaming chat with memory: {e}")
            yield f"Error: {str(e)}"
