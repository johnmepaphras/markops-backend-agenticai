"""Tests for JWT utilities."""

import pytest
from datetime import datetime, timedelta

from app.auth.jwt import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_password_hash,
    verify_password,
)


def test_password_hashing():
    """Test password hashing and verification."""
    password = "mysecretpassword"
    hashed = get_password_hash(password)
    
    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrongpassword", hashed)


def test_create_access_token():
    """Test access token creation."""
    user_id = "123e4567-e89b-12d3-a456-426614174000"
    token = create_access_token(user_id)
    
    assert isinstance(token, str)
    assert len(token) > 0
    
    payload = decode_token(token)
    assert payload is not None
    assert payload["sub"] == user_id
    assert payload["type"] == "access"


def test_create_refresh_token():
    """Test refresh token creation."""
    user_id = "123e4567-e89b-12d3-a456-426614174000"
    token = create_refresh_token(user_id)
    
    assert isinstance(token, str)
    assert len(token) > 0
    
    payload = decode_token(token)
    assert payload is not None
    assert payload["sub"] == user_id
    assert payload["type"] == "refresh"


def test_decode_invalid_token():
    """Test decoding invalid token."""
    invalid_token = "invalid.token.here"
    payload = decode_token(invalid_token)
    
    assert payload is None


def test_token_expiration():
    """Test token expiration."""
    user_id = "123e4567-e89b-12d3-a456-426614174000"
    
    # Create token that expires immediately
    token = create_access_token(user_id, expires_delta=timedelta(seconds=-1))
    payload = decode_token(token)
    
    # Token should be invalid due to expiration
    assert payload is None
