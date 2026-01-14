"""AI chat API router."""

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.ai.graph.workflows import process_query
from app.ai.models import Conversation, Message
from app.auth.permissions import CurrentUser
from app.dependencies import DBSession
from app.logging_config import get_logger
from sqlalchemy import select

logger = get_logger(__name__)
router = APIRouter()


# Schemas
class ChatRequest(BaseModel):
    """Schema for chat request."""

    message: str
    conversation_id: uuid.UUID | None = None


class ChatResponse(BaseModel):
    """Schema for chat response."""

    conversation_id: uuid.UUID
    message: str


class ConversationResponse(BaseModel):
    """Schema for conversation response."""

    id: uuid.UUID
    title: str | None
    created_at: str
    message_count: int


# Endpoints
@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest, current_user: CurrentUser, db: DBSession
) -> ChatResponse:
    """
    Send a message to the AI chat.
    
    Args:
        request: Chat request
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        AI response
    """
    logger.info("chat_request_received", user_id=current_user.id, message=request.message)

    # Get or create conversation
    if request.conversation_id:
        result = await db.execute(
            select(Conversation).where(
                Conversation.id == request.conversation_id,
                Conversation.user_id == current_user.id,
            )
        )
        conversation = result.scalar_one_or_none()
        
        if not conversation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found",
            )
    else:
        # Create new conversation
        conversation = Conversation(user_id=current_user.id)
        db.add(conversation)
        await db.flush()

    # Save user message
    user_message = Message(
        conversation_id=conversation.id,
        role="user",
        content=request.message,
    )
    db.add(user_message)

    # Process query through AI workflow
    try:
        ai_response = await process_query(request.message)
    except Exception as e:
        logger.error("ai_processing_failed", error=str(e))
        ai_response = "I'm sorry, I encountered an error processing your request."

    # Save AI response
    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=ai_response,
    )
    db.add(assistant_message)

    await db.commit()

    logger.info("chat_response_generated", conversation_id=conversation.id)

    return ChatResponse(
        conversation_id=conversation.id,
        message=ai_response,
    )


@router.get("/conversations", response_model=list[ConversationResponse])
async def list_conversations(
    current_user: CurrentUser, db: DBSession
) -> list[ConversationResponse]:
    """
    List all conversations for the current user.
    
    Args:
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        List of conversations
    """
    result = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
    )
    conversations = result.scalars().all()

    return [
        ConversationResponse(
            id=conv.id,
            title=conv.title,
            created_at=conv.created_at.isoformat(),
            message_count=len(conv.messages),
        )
        for conv in conversations
    ]


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: uuid.UUID, current_user: CurrentUser, db: DBSession
):
    """
    Get conversation details with message history.
    
    Args:
        conversation_id: Conversation ID
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        Conversation with messages
    """
    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
    )
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )

    return {
        "id": conversation.id,
        "title": conversation.title,
        "created_at": conversation.created_at.isoformat(),
        "messages": [
            {
                "id": msg.id,
                "role": msg.role,
                "content": msg.content,
                "created_at": msg.created_at.isoformat(),
            }
            for msg in conversation.messages
        ],
    }


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID, current_user: CurrentUser, db: DBSession
) -> None:
    """
    Delete a conversation.
    
    Args:
        conversation_id: Conversation ID
        current_user: Current authenticated user
        db: Database session
    """
    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
    )
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )

    await db.delete(conversation)
    await db.commit()
