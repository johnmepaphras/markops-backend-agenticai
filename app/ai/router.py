"""AI chat API router."""

import uuid

from datetime import date, datetime, timedelta
from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel
from typing import Annotated, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.graph.workflows import process_query
from app.ai.models import Conversation, Message
from app.ai.schemas import CampaignSummaryResponse, ReportRequest
from app.ai.service import AIService
from app.analytics.service import AnalyticsService
from app.auth.permissions import CurrentUser, require_role, CurrentClientId
from app.dependencies import DBSession
from app.logging_config import get_logger
from sqlalchemy import select
from app.database import get_db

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

    
async def get_analytics_service(
    session: Annotated[AsyncSession, Depends(get_db)]
) -> AnalyticsService:
    """Dependency to get AIService instance."""
    return AnalyticsService(session=session)

async def get_ai_service(
    session: Annotated[AsyncSession, Depends(get_db)]
) -> AIService:
    """Dependency to get AIService instance."""
    return AIService(session=session)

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

@router.post('/ask', response_model=None)
async def ask_agent(
        client_id: CurrentClientId,
        request: ReportRequest, 
        service: AIService = Depends(get_ai_service),
        analytics_service: AIService = Depends(get_analytics_service),
        _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
    ):
    try:
        start_dt = datetime.strptime(request.start_date, "%Y-%m-%d").date()
        end_dt = datetime.strptime(request.end_date, "%Y-%m-%d").date()
        result = await analytics_service.send_data_to_ai(str(client_id), request.campaign_id, start_dt, end_dt)
        markdown_data = result["markdown_data"]
        prompt = f"""
        Based on the following campaign performance data, generate a business summary.

        {markdown_data}
        """
        response = await service.handle_query(prompt)
        ai_result: CampaignSummaryResponse = response.content
        await analytics_service.store_ai_reports(
            campaign_id=request.campaign_id,
            client_id=str(client_id),
            profile_id=result["data"]["profile_id"],
            data=result["data"],
            content=ai_result.summary,
            alerts=ai_result.alerts
        )
        return {
            "response": ai_result.summary,
            "data": result["data"],
            "alerts":ai_result.alerts
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@router.get("/reports", response_model=None)
async def list_reports(
    client_id: CurrentClientId,
    analytics_service: AIService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    return await analytics_service.get_ai_report_list(str(client_id))
    
@router.get("/reports/{report_id}", response_model=None)
async def list_reports(
    report_id: str,
    client_id: CurrentClientId,
    analytics_service: AIService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    return await analytics_service.get_ai_report(str(client_id), report_id)

@router.put("/alerts/{alert_id}", response_model=None)
async def update_alert_status(
    alert_id: str,
    action: str,
    client_id: CurrentClientId,
    analytics_service: AIService = Depends(get_analytics_service),
    _: dict = Depends(require_role("superadmin", "clientadmin", "admin")),
):
    return await analytics_service.update_alert_action(str(client_id), alert_id, action)

@router.delete("/reports/{report_id}")
async def delete_report(
    report_id: str,
    client_id: CurrentClientId,
    analytics_service: AIService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "superadmin")),
):
    return await analytics_service.delete_ai_report(report_id)

@router.get("/alerts", response_model=None)
async def list_reports(
    client_id: CurrentClientId,
    analytics_service: AIService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    return await analytics_service.get_alert_list(str(client_id))
    
@router.get("/alerts/{alert_id}", response_model=None)
async def list_reports(
    alert_id: str,
    client_id: CurrentClientId,
    analytics_service: AIService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    return await analytics_service.get_alert(str(client_id), alert_id)