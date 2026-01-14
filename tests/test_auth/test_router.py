"""Tests for authentication endpoints."""

import pytest
from httpx import AsyncClient

from app.auth.models import User


@pytest.mark.asyncio
async def test_register_user(client: AsyncClient):
    """Test user registration."""
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "newuser@example.com",
            "full_name": "New User",
            "password": "securepassword123",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "newuser@example.com"
    assert data["full_name"] == "New User"
    assert "id" in data
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_register_duplicate_email(client: AsyncClient, test_user: User):
    """Test registration with duplicate email."""
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "test@example.com",
            "full_name": "Duplicate User",
            "password": "password123",
        },
    )
    assert response.status_code == 400
    assert "already registered" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient, test_user: User):
    """Test successful login."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "test@example.com", "password": "testpassword123"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_invalid_credentials(client: AsyncClient, test_user: User):
    """Test login with invalid credentials."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "test@example.com", "password": "wrongpassword"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_current_user(client: AsyncClient, auth_headers: dict):
    """Test getting current user info."""
    response = await client.get("/api/v1/auth/me", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "test@example.com"
    assert data["full_name"] == "Test User"


@pytest.mark.asyncio
async def test_get_current_user_unauthorized(client: AsyncClient):
    """Test getting current user without authentication."""
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_update_current_user(client: AsyncClient, auth_headers: dict):
    """Test updating current user."""
    response = await client.put(
        "/api/v1/auth/me",
        headers=auth_headers,
        json={"full_name": "Updated Name"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["full_name"] == "Updated Name"


@pytest.mark.asyncio
async def test_refresh_token(client: AsyncClient, test_user: User):
    """Test refreshing access token."""
    # Login to get tokens
    login_response = await client.post(
        "/api/v1/auth/login",
        json={"email": "test@example.com", "password": "testpassword123"},
    )
    refresh_token = login_response.json()["refresh_token"]
    
    # Refresh token
    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data


@pytest.mark.asyncio
async def test_list_users_as_admin(client: AsyncClient, admin_headers: dict, test_user: User):
    """Test listing users as admin."""
    response = await client.get("/api/v1/auth/users", headers=admin_headers)
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 2  # test_user and test_superuser


@pytest.mark.asyncio
async def test_list_users_as_regular_user(client: AsyncClient, auth_headers: dict):
    """Test listing users as regular user (should fail)."""
    response = await client.get("/api/v1/auth/users", headers=auth_headers)
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_create_role_as_admin(client: AsyncClient, admin_headers: dict):
    """Test creating a role as admin."""
    response = await client.post(
        "/api/v1/auth/roles",
        headers=admin_headers,
        json={
            "name": "viewer",
            "description": "Read-only access",
            "permission_ids": [],
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "viewer"
    assert data["description"] == "Read-only access"


@pytest.mark.asyncio
async def test_list_permissions(client: AsyncClient, auth_headers: dict, test_permission):
    """Test listing permissions."""
    response = await client.get("/api/v1/auth/permissions", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1
