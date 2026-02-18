"""RBAC permission decorators and utilities."""

import uuid
from functools import wraps
from typing import Annotated, Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import decode_token
from app.auth.models import User, Permission
from app.dependencies import DBSession

security = HTTPBearer()


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
    db: DBSession,
) -> User:
    """
    Get the current authenticated user from JWT token.
    
    Args:
        credentials: HTTP bearer credentials
        db: Database session
        
    Returns:
        Current user
        
    Raises:
        HTTPException: If token is invalid or user not found
    """
    token = credentials.credentials
    payload = decode_token(token)
    
    if payload is None or payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Fetch user from database
    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user",
        )
    
    return user


async def get_current_active_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """
    Get the current active user.
    
    Args:
        current_user: Current user from get_current_user
        
    Returns:
        Current active user
    """
    return current_user


async def get_current_superuser(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """
    Get the current superuser.
    
    Args:
        current_user: Current user from get_current_user
        
    Returns:
        Current superuser
        
    Raises:
        HTTPException: If user is not a superuser
    """
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )
    return current_user

async def get_current_client_id(
    current_user: Annotated[User, Depends(get_current_active_user)]
) -> uuid.UUID:
    
    if current_user.client_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not associated with any client",
        )
    
    return current_user.client_id

async def get_current_user_id(
    current_user: Annotated[User, Depends(get_current_active_user)]
) -> uuid.UUID:
    return current_user.id


# Type aliases for dependencies
CurrentUser = Annotated[User, Depends(get_current_active_user)]
CurrentSuperuser = Annotated[User, Depends(get_current_superuser)]
CurrentClientId = Annotated[uuid.UUID, Depends(get_current_client_id)]
CurrentUserId = Annotated[uuid.UUID, Depends(get_current_user_id)]


def require_permission(resource: str, action: str) -> Callable:
    """
    Decorator to require specific permission for an endpoint.
    
    Args:
        resource: Resource name (e.g., "reports")
        action: Action name (e.g., "read", "write", "delete")
        
    Returns:
        Decorator function
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract user from kwargs
            user: User | None = kwargs.get("current_user")
            
            if user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )
            
            # Superusers have all permissions
            if user.is_superuser:
                return await func(*args, **kwargs)
            
            # Check if user has required permission
            has_permission = False
            for role in user.roles:
                for permission in role.permissions:
                    if permission.resource == resource and permission.action == action:
                        has_permission = True
                        break
                if has_permission:
                    break
            
            if not has_permission:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission denied: {resource}:{action}",
                )
            
            return await func(*args, **kwargs)
        
        return wrapper
    
    return decorator


def has_role(role_name: str) -> Callable:
    """
    Decorator to require specific role for an endpoint.
    
    Args:
        role_name: Role name (e.g., "admin", "analyst")
        
    Returns:
        Decorator function
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract user from kwargs
            user: User | None = kwargs.get("current_user")
            
            if user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )
            
            # Superusers have all roles
            if user.is_superuser:
                return await func(*args, **kwargs)
            
            # Check if user has required role
            user_has_role = any(role.name == role_name for role in user.roles)
            
            if not user_has_role:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Role required: {role_name}",
                )
            
            return await func(*args, **kwargs)
        
        return wrapper
    
    return decorator


def require_role(*role_names: str) -> Callable:
    """
    Dependency to require one of multiple roles for an endpoint.

    Args:
        *role_names: Allowed role names (e.g., "admin", "analyst", "manager")
    """

    async def dependency(
        current_user: Annotated[User, Depends(get_current_active_user)]
    ) -> User:
        # Superusers have all roles
        if current_user.is_superuser:
            return current_user

        # Extract user's role names
        user_roles = {role.name for role in current_user.roles}

        # Check if user has at least one required role
        if not any(role in user_roles for role in role_names):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"One of these roles required: {', '.join(role_names)}",
            )

        return current_user

    return dependency

