from fastapi import APIRouter, HTTPException, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
import json
import asyncio
import logging

from ..models.schemas import (
    ChatRequest,
    ConversationCreateRequest,
    ConversationResponse,
    ConversationUpdateRequest,
    ConversationWithMessagesResponse,
)
from ..services.conversation_services import (
    create_conversation,
    get_conversation,
    list_conversations,
    get_conversation_details,
    get_conversation_with_messages,
    delete_conversation,
    update_conversation_title,
    update_conversation_title_with_ai,
)
from ..services.memory_service import ConversationMemoryService
from ..database.connection import get_db

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger(__name__)


@router.post("/conversations/", response_model=ConversationResponse)
async def create_new_conversation(
    request: ConversationCreateRequest, db: AsyncSession = Depends(get_db)
):
    """Create a new conversation record"""
    try:
        return await create_conversation(request, db)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@router.get("/conversations/", response_model=list[ConversationResponse])
async def list_user_conversations(
    user_id: str = Query(..., description="User ID to list conversations for"),
    limit: int = Query(50, ge=1, le=100, description="Max conversations to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    db: AsyncSession = Depends(get_db),
):
    """List conversations for a user"""
    try:
        conversations = await list_conversations(user_id, db, limit, offset)
        return conversations
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@router.get(
    "/conversations/{conversation_id}", response_model=ConversationWithMessagesResponse
)
async def get_conversation_messages(
    conversation_id: UUID,
    limit: int = Query(100, ge=1, le=500, description="Max messages to retrieve"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    db: AsyncSession = Depends(get_db),
):
    """Get conversation with all its messages"""
    try:
        conversation = await get_conversation_with_messages(
            conversation_id, db, limit, offset
        )
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return conversation
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@router.put("/conversations/{conversation_id}", response_model=ConversationResponse)
async def rename_conversation(
    conversation_id: UUID,
    request: ConversationUpdateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Update conversation title (rename)"""
    try:
        conversation = await get_conversation(conversation_id, db)
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")

        success = await update_conversation_title(conversation_id, request.title, db)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to update conversation")

        updated_conversation = await get_conversation_details(conversation_id, db)
        return updated_conversation
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@router.delete("/conversations/{conversation_id}")
async def delete_conversation_endpoint(
    conversation_id: UUID, db: AsyncSession = Depends(get_db)
):
    """Soft delete a conversation"""
    try:
        conversation = await get_conversation(conversation_id, db)
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")

        success = await delete_conversation(conversation_id, db)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to delete conversation")

        return {
            "message": "Conversation deleted successfully",
            "conversation_id": str(conversation_id),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@router.get("/usage/users/{user_id}")
async def get_user_usage_statistics(
    user_id: str,
    days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    db: AsyncSession = Depends(get_db),
):
    """Get comprehensive user token usage and cost statistics"""
    try:
        memory_service = ConversationMemoryService()
        stats = await memory_service.get_user_usage_stats(user_id, db, days)
        return stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Usage stats error: {str(e)}")


@router.get("/usage/conversations/{conversation_id}")
async def get_conversation_usage_statistics(
    conversation_id: UUID, db: AsyncSession = Depends(get_db)
):
    """Get token usage statistics for a specific conversation"""
    try:
        memory_service = ConversationMemoryService()
        stats = await memory_service.get_conversation_usage_stats(conversation_id, db)
        return stats
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Conversation usage stats error: {str(e)}"
        )


@router.post("/stream")
async def stream_chat(request: ChatRequest, db: AsyncSession = Depends(get_db)):
    """Stream chat responses for real-time updates"""

    async def generate():
        try:
            conversation_id = request.conversation_id
            is_new = False

            if not conversation_id:
                conv_request = ConversationCreateRequest(
                    user_id=request.user_id,
                    title=None,
                )
                conversation = await create_conversation(conv_request, db)
                conversation_id = conversation.conversation_id
                is_new = True

                metadata = {
                    "type": "metadata",
                    "conversation_id": str(conversation_id),
                    "is_new_conversation": is_new,
                }
                yield f"data: {json.dumps(metadata)}\n\n"
            else:
                conversation = await get_conversation(conversation_id, db)
                if not conversation:
                    error_data = {"type": "error", "error": "Conversation not found"}
                    yield f"data: {json.dumps(error_data)}\n\n"
                    return

            memory_service = ConversationMemoryService()
            full_response = ""

            async for chunk in memory_service.stream_chat_with_memory(
                conversation_id, request.query, db, request.user_id
            ):
                if chunk.startswith("Error:"):
                    yield f"data: {json.dumps({'type': 'error', 'error': chunk})}\n\n"
                    return

                full_response += chunk
                yield f"data: {json.dumps({'type': 'content', 'content': chunk})}\n\n"

                await asyncio.sleep(0.01)

            updated_title = None
            if is_new and full_response:
                try:
                    logger.info(
                        f"Generating AI title for conversation {conversation_id}"
                    )
                    success, title = await update_conversation_title_with_ai(
                        conversation_id, request.query, full_response, db
                    )
                    if success:
                        updated_title = title
                        logger.info(f"AI-generated title: {updated_title}")
                    else:
                        logger.warning(
                            f"Title update returned False for conversation {conversation_id}"
                        )
                except Exception as title_error:
                    logger.error(f"Failed to update conversation title: {title_error}")

            completion_data = {
                "type": "done",
                "conversation_id": str(conversation_id),
                "full_response": full_response,
            }
            if updated_title:
                completion_data["updated_title"] = updated_title

            yield f"data: {json.dumps(completion_data)}\n\n"

        except Exception as e:
            logger.error(f"Streaming error: {e}")
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
