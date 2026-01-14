"""Tests for AI chat endpoints."""

import pytest
from httpx import AsyncClient

from app.auth.models import User


@pytest.mark.asyncio
async def test_send_chat_message(client: AsyncClient, auth_headers: dict):
    """Test sending a chat message."""
    response = await client.post(
        "/api/v1/ai/chat",
        headers=auth_headers,
        json={"message": "What is my campaign performance?"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "conversation_id" in data
    assert "message" in data
    assert isinstance(data["message"], str)


@pytest.mark.asyncio
async def test_send_chat_message_unauthorized(client: AsyncClient):
    """Test sending chat message without authentication."""
    response = await client.post(
        "/api/v1/ai/chat",
        json={"message": "Test message"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_list_conversations(client: AsyncClient, auth_headers: dict):
    """Test listing conversations."""
    # Create a conversation first
    await client.post(
        "/api/v1/ai/chat",
        headers=auth_headers,
        json={"message": "Test message"},
    )
    
    # List conversations
    response = await client.get("/api/v1/ai/conversations", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1


@pytest.mark.asyncio
async def test_get_conversation(client: AsyncClient, auth_headers: dict):
    """Test getting conversation details."""
    # Create a conversation
    chat_response = await client.post(
        "/api/v1/ai/chat",
        headers=auth_headers,
        json={"message": "Test message"},
    )
    conversation_id = chat_response.json()["conversation_id"]
    
    # Get conversation
    response = await client.get(
        f"/api/v1/ai/conversations/{conversation_id}",
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == conversation_id
    assert "messages" in data
    assert len(data["messages"]) >= 2  # User message + AI response


@pytest.mark.asyncio
async def test_delete_conversation(client: AsyncClient, auth_headers: dict):
    """Test deleting a conversation."""
    # Create a conversation
    chat_response = await client.post(
        "/api/v1/ai/chat",
        headers=auth_headers,
        json={"message": "Test message"},
    )
    conversation_id = chat_response.json()["conversation_id"]
    
    # Delete conversation
    response = await client.delete(
        f"/api/v1/ai/conversations/{conversation_id}",
        headers=auth_headers,
    )
    assert response.status_code == 204
    
    # Verify deletion
    get_response = await client.get(
        f"/api/v1/ai/conversations/{conversation_id}",
        headers=auth_headers,
    )
    assert get_response.status_code == 404


@pytest.mark.asyncio
async def test_continue_conversation(client: AsyncClient, auth_headers: dict):
    """Test continuing an existing conversation."""
    # Create initial message
    first_response = await client.post(
        "/api/v1/ai/chat",
        headers=auth_headers,
        json={"message": "First message"},
    )
    conversation_id = first_response.json()["conversation_id"]
    
    # Send follow-up message
    second_response = await client.post(
        "/api/v1/ai/chat",
        headers=auth_headers,
        json={
            "message": "Follow-up question",
            "conversation_id": conversation_id,
        },
    )
    assert second_response.status_code == 200
    assert second_response.json()["conversation_id"] == conversation_id
    
    # Verify conversation has multiple messages
    get_response = await client.get(
        f"/api/v1/ai/conversations/{conversation_id}",
        headers=auth_headers,
    )
    messages = get_response.json()["messages"]
    assert len(messages) >= 4  # 2 user messages + 2 AI responses
