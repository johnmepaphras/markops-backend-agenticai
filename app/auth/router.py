"""Authentication API router."""

from typing import Any, List
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from uuid import UUID

from app.auth.models import User
from app.auth.permissions import CurrentClientId, CurrentSuperuser, CurrentUser, get_current_user, require_role
from app.auth.schemas import (
    AssignRolesRequest,
    LoginRequest,
    PermissionCreate,
    PermissionResponse,
    ProfileCreate,
    ProfileResponse,
    ProfileUpdate,
    RefreshTokenRequest,
    ClientCreate,
    ClientUpdate,
    ClientResponse,
    RegisterUser,
    RoleCreate,
    RoleResponse,
    RoleUpdate,
    Token,
    UserCreate,
    UserResponse,
    UserUpdate,
    UserResponseCreate,
)
from app.auth.service import AuthService, ClientService, PermissionService, RoleService
from app.dependencies import DBSession

router = APIRouter()


# Authentication endpoints
@router.post("/register", response_model=UserResponseCreate, status_code=status.HTTP_201_CREATED)
async def create_client_user(
    register_data: RegisterUser, db: DBSession
):
    """Create a new client (Superadmin only)."""
    client_data = ClientCreate(
        name=register_data.name,
        slug=register_data.slug,
        is_active=register_data.is_active,
    )
    client = await ClientService.create_client(db, client_data)
    target_client_id = client.id
    user_data = UserCreate(
        email=register_data.email,
        full_name=register_data.full_name,
        password=register_data.password,
    )
    user = await AuthService.register_user(db, user_data, target_client_id)
    return user

@router.post("/login", response_model=Token)
async def login(login_data: LoginRequest, db: DBSession) -> Token:
    """
    Login and get JWT tokens.
    
    Args:
        login_data: Login credentials
        db: Database session
        
    Returns:
        JWT access and refresh tokens
    """
    return await AuthService.authenticate_user(db, login_data)


@router.post("/refresh", response_model=Token)
async def refresh_token(refresh_data: RefreshTokenRequest, db: DBSession) -> Token:
    """
    Refresh access token using refresh token.
    
    Args:
        refresh_data: Refresh token data
        db: Database session
        
    Returns:
        New JWT tokens
    """
    return await AuthService.refresh_access_token(db, refresh_data.refresh_token)


@router.get("/me", response_model=None, status_code=status.HTTP_200_OK)
async def get_current_user_info(
    current_user: CurrentUser, 
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
    ):
    """
    Get current user information.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Current user data
    """
    return current_user


@router.put("/me", response_model=UserResponse)
async def update_current_user_info(
    user_data: UserUpdate, current_user: CurrentUser, db: DBSession,
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
) -> User:
    """
    Update current user information.
    
    Args:
        user_data: Update data
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        Updated user data
    """
    return await AuthService.update_user(db, current_user.id, user_data)


# Client management endpoints (Superadmin only)
@router.post("/clients", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
async def create_client(
    client_data: ClientCreate, current_user: CurrentSuperuser, db: DBSession,
    _: dict = Depends(require_role("superadmin")),
):
    """Create a new client (Superadmin only)."""
    return await ClientService.create_client(db, client_data)


@router.get("/clients", response_model=list[ClientResponse])
async def list_clients(
    skip: int = 0,
    limit: int = 100,
    current_user: CurrentSuperuser = None,
    db: DBSession = None,
    _: dict = Depends(require_role("superadmin")),
):
    """List all clients (Superadmin only)."""
    return await ClientService.get_clients(db, skip, limit)


@router.get("/clients/{client_id}", response_model=ClientResponse)
async def get_client(
    client_id: uuid.UUID, current_user: CurrentSuperuser, db: DBSession,
    _: dict = Depends(require_role("superadmin")),
):
    """Get client by ID (Superadmin only)."""
    client = await ClientService.get_client_by_id(db, client_id)
    if not client:
         raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client not found",
        )
    return client


@router.put("/clients/{client_id}", response_model=ClientResponse)
async def update_client(
    client_id: uuid.UUID,
    client_data: ClientUpdate,
    current_user: CurrentSuperuser,
    db: DBSession,
    _: dict = Depends(require_role("superadmin")),
):
    """Update client (Superadmin only)."""
    return await ClientService.update_client(db, client_id, client_data)


@router.delete("/clients/{client_id}")
async def delete_client(
    client_id: uuid.UUID, current_user: CurrentSuperuser, db: DBSession,
    _: dict = Depends(require_role("superadmin")),
):
    """Delete client (Superadmin only)."""
    await ClientService.delete_client(db, client_id)
    return 'Client Deleted Successfully'


# User management endpoints (Admin only)
@router.get("/users", response_model=list[UserResponse])
async def list_users(
    skip: int = 0,
    limit: int = 100,
    current_user: CurrentUser = None,
    db: DBSession = None,
    _: dict = Depends(require_role("clientadmin", "superadmin")),
) -> list[User]:
    """
    List users.
    Superadmin: lists all users.
    ClientAdmin: lists users in their client only.
    """
    if current_user.is_superuser:
        return await AuthService.get_users(db, skip, limit)
    
    # Check if ClientAdmin
    is_client_admin = any(role.name == "clientadmin" for role in current_user.roles)
    if is_client_admin and current_user.client_id:
        # TODO: Implement get users by client_id in AuthService
        # For now, fetching all and filtering (efficient for small scale, bad for large)
        # Proper way: Add get_users_by_client_id to AuthService
        all_users = await AuthService.get_users(db, 0, 1000) # Increased limit
        return [u for u in all_users if u.client_id == current_user.client_id]

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Not enough permissions",
    )


@router.post("/users", response_model=UserResponseCreate, status_code=status.HTTP_201_CREATED)
async def create_user(
    user_data: UserCreate, current_user: CurrentUser, db: DBSession,
    _: dict = Depends(require_role("clientadmin", "superadmin")),
) -> User:
    """
    Create a new user.
    Superadmin: Can create user for any client.
    ClientAdmin: Can create user only for their client.
    """
    target_client_id = user_data.client_id
    
    if current_user.is_superuser:
        return await AuthService.register_user(db, user_data, target_client_id)
    
    # Check if ClientAdmin
    is_client_admin = any(role.name == "clientadmin" for role in current_user.roles)
    if is_client_admin and current_user.client_id:
        if target_client_id and target_client_id != current_user.client_id:
             raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot create user for another client",
            )
        # Force client_id
        return await AuthService.register_user(db, user_data, current_user.client_id)
        
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Not enough permissions",
    )


@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: uuid.UUID, current_user: CurrentUser, db: DBSession,
    _: dict = Depends(require_role("clientadmin", "superadmin")),
) -> User:
    """
    Get user by ID.
    Superadmin: Can access any user.
    ClientAdmin: Can access users in their client.
    """
    user = await AuthService.get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
        
    if current_user.is_superuser:
        return user
        
    if user.id == current_user.id:
        return user
        
    # Check if ClientAdmin
    is_client_admin = any(role.name == "clientadmin" for role in current_user.roles)
    if is_client_admin and current_user.client_id and user.client_id == current_user.client_id:
        return user
        
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Not enough permissions",
    )


@router.put("/users/{user_id}", response_model=UserResponseCreate)
async def update_user(
    user_id: uuid.UUID,
    user_data: UserUpdate,
    current_user: CurrentUser,
    db: DBSession,
    _: dict = Depends(require_role("clientadmin", "superadmin")),
) -> User:
    """
    Update user.
    """
    # Verify access rights (similar to get_user)
    user = await AuthService.get_user_by_id(db, user_id)
    if not user:
         raise HTTPException(status_code=404, detail="User not found")

    if not current_user.is_superuser:
        is_client_admin = any(role.name == "clientadmin" for role in current_user.roles)
        if not (is_client_admin and current_user.client_id and user.client_id == current_user.client_id):
             raise HTTPException(status_code=403, detail="Not enough permissions")
        
        # Prevent client admin from changing client_id??
        # Yes, modifying user_data to ignore client_id if not superuser
        user_data.client_id = None # Force ignore

    return await AuthService.update_user(db, user_id, user_data)


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: uuid.UUID, current_user: CurrentUser, db: DBSession,
    _: dict = Depends(require_role("clientadmin", "superadmin")),
) -> None:
    """
    Delete user.
    """
    user = await AuthService.get_user_by_id(db, user_id)
    if not user:
         raise HTTPException(status_code=404, detail="User not found")
         
    if not current_user.is_superuser:
        is_client_admin = any(role.name == "clientadmin" for role in current_user.roles)
        if not (is_client_admin and current_user.client_id and user.client_id == current_user.client_id):
             raise HTTPException(status_code=403, detail="Not enough permissions")

    await AuthService.delete_user(db, user_id)
    return 'User Deleted Successfully'


@router.post("/users/{user_id}/roles", response_model=UserResponse)
async def assign_user_roles(
    user_id: uuid.UUID,
    roles_data: AssignRolesRequest,
    current_user: CurrentUser,
    db: DBSession,
    _: dict = Depends(require_role("clientadmin", "superadmin")),
) -> User:
    """
    Assign roles to a user.
    """
    # Add RBAC check
    user = await AuthService.get_user_by_id(db, user_id)
    if not user:
         raise HTTPException(status_code=404, detail="User not found")
         
    if not current_user.is_superuser:
        is_client_admin = any(role.name == "clientadmin" for role in current_user.roles)
        # TODO: Prevent ClientAdmin from assigning Superadmin role or roles they don't have permission for
        if not (is_client_admin and current_user.client_id and user.client_id == current_user.client_id):
             raise HTTPException(status_code=403, detail="Not enough permissions")

    return await AuthService.assign_roles(db, user_id, roles_data.role_ids)


# Role management endpoints
@router.get("/roles", response_model=list[RoleResponse])
async def list_roles(current_user: CurrentUser, db: DBSession, _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),) -> list:
    """
    List all roles.
    
    Args:
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        List of roles
    """
    return await RoleService.get_roles(db)


@router.post("/roles", response_model=RoleResponse, status_code=status.HTTP_201_CREATED)
async def create_role(
    role_data: RoleCreate, current_user: CurrentSuperuser, db: DBSession,
    _: dict = Depends(require_role("superadmin")),
):
    """
    Create a new role (admin only).
    
    Args:
        role_data: Role creation data
        current_user: Current superuser
        db: Database session
        
    Returns:
        Created role
    """
    return await RoleService.create_role(db, role_data)


@router.get("/roles/{role_id}", response_model=RoleResponse)
async def get_role(role_id: uuid.UUID, current_user: CurrentUser, db: DBSession, _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),):
    """
    Get role by ID.
    
    Args:
        role_id: Role ID
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        Role data
    """
    role = await RoleService.get_role_by_id(db, role_id)
    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Role not found",
        )
    return role


@router.put("/roles/{role_id}", response_model=RoleResponse)
async def update_role(
    role_id: uuid.UUID,
    role_data: RoleUpdate,
    current_user: CurrentSuperuser,
    db: DBSession,
    _: dict = Depends(require_role("superadmin")),
):
    """
    Update role (admin only).
    
    Args:
        role_id: Role ID
        role_data: Update data
        current_user: Current superuser
        db: Database session
        
    Returns:
        Updated role
    """
    return await RoleService.update_role(db, role_id, role_data)


@router.delete("/roles/{role_id}")
async def delete_role(role_id: uuid.UUID, current_user: CurrentSuperuser, db: DBSession, _: dict = Depends(require_role("superadmin")),) -> None:
    """
    Delete role (admin only).
    
    Args:
        role_id: Role ID
        current_user: Current superuser
        db: Database session
    """
    await RoleService.delete_role(db, role_id)
    return 'Role Deleted Successfully'


# Permission management endpoints
@router.get("/permissions", response_model=list[PermissionResponse])
async def list_permissions(current_user: CurrentUser, db: DBSession, _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin"))) -> list:
    """
    List all permissions.
    
    Args:
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        List of permissions
    """
    return await PermissionService.get_permissions(db)


@router.post(
    "/permissions", response_model=PermissionResponse, status_code=status.HTTP_201_CREATED
)
async def create_permission(
    permission_data: PermissionCreate, current_user: CurrentSuperuser, db: DBSession, _: dict = Depends(require_role("clientadmin", "superadmin"))
):
    """
    Create a new permission (admin only).
    
    Args:
        permission_data: Permission creation data
        current_user: Current superuser
        db: Database session
        
    Returns:
        Created permission
    """
    return await PermissionService.create_permission(db, permission_data)

@router.post("/users/{user_id}/profile-image", status_code=status.HTTP_200_OK)
async def upload_user_profile_image(
    user_id: UUID,
    current_user: CurrentUser,
    db: DBSession,
    file: UploadFile = File(...),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "superadmin")),
):
    if file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(
            status_code=400,
            detail="Invalid image type",
        )
    return await AuthService.upload_user_profile(db, user_id, file) 

@router.get("/users/{user_id}/profile", status_code=status.HTTP_200_OK)
async def get_user_profile(
    user_id: UUID,
    current_user: CurrentUser,
    db: DBSession,
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    return await AuthService.get_user_profile(db, user_id)

@router.post("/profile", response_model=ProfileResponse, status_code=status.HTTP_200_OK)
async def create_client_profile(
    payload: ProfileCreate,
    client_id: CurrentClientId,
    db: DBSession,
    _: dict = Depends(require_role("clientadmin", "superadmin")),
):
    return await AuthService.create_client_profile(db, client_id, payload)

@router.get("/profiles", response_model=List[ProfileResponse], status_code=status.HTTP_200_OK)
async def get_profiles(
    client_id: CurrentClientId,
    db: DBSession,
    _: dict = Depends(require_role("clientadmin", "admin", "superadmin")),
):
    return await AuthService.get_client_profiles(db, client_id)

@router.post("/users/{user_id}/assign-profile/{profile_id}")
async def assign_profile_to_user(
    user_id: uuid.UUID,
    profile_id: uuid.UUID,
    client_id: CurrentClientId,
    db: DBSession,
    _: dict = Depends(require_role("clientadmin", "superadmin")),
):
    return await AuthService.assign_profile_to_user(db, client_id, user_id, profile_id)


@router.get("/users/{user_id}/profiles", response_model=None)
async def get_user_profiles(
    user_id: uuid.UUID,
    client_id: CurrentClientId,
    db: DBSession,
    _: dict = Depends(require_role("clientadmin", "admin", "superadmin")),
):
    return await AuthService.get_user_profiles(db, user_id, client_id)

@router.put("/profiles/{profile_id}", response_model=ProfileResponse)
async def update_client_profile(
    payload: ProfileUpdate,
    client_id: CurrentClientId,
    profile_id: uuid.UUID,
    db: DBSession,
    _: dict = Depends(require_role("clientadmin", "superadmin")),
):
    return await AuthService.update_profile(db, client_id, profile_id, payload)

@router.get("/profiles/{profile_id}", response_model=None)
async def get_client_profile(
    client_id: CurrentClientId,
    profile_id: uuid.UUID,
    db: DBSession,
    _: dict = Depends(require_role("clientadmin", "admin", "superadmin")),
):
    return await AuthService.get_client_profile_by_id(db, client_id, profile_id)

@router.delete("/profiles/{profile_id}", response_model=None)
async def delete_profile(
    profile_id: uuid.UUID,
    client_id: CurrentClientId,
    db: DBSession,
    _: dict = Depends(require_role("clientadmin", "superadmin")),
):
    return await AuthService.delete_profile(db, client_id, profile_id)