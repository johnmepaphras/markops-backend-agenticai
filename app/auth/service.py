"""Authentication service layer."""

import uuid
from datetime import timedelta

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.jwt import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_password_hash,
    verify_password,
)
from app.auth.models import Client, Permission, Profile, Role, User
from app.auth.schemas import (
    ClientCreate,
    ClientUpdate,
    LoginRequest,
    PermissionCreate,
    ProfileCreate,
    ProfileUpdate,
    RoleCreate,
    RoleUpdate,
    Token,
    UserCreate,
    UserUpdate,
)
from app.config import get_settings
from app.utils.blob_storage import generate_view_sas, upload_profile_image

settings = get_settings()


class AuthService:
    """Service for authentication operations."""

    @staticmethod
    async def register_user(
        db: AsyncSession, user_data: UserCreate, client_id: uuid.UUID | None = None
    ) -> User:
        """
        Register a new user.
        
        Args:
            db: Database session
            user_data: User creation data
            client_id: Optional client ID
            
        Returns:
            Created user
            
        Raises:
            HTTPException: If email already exists
        """
        # Check if email already exists
        result = await db.execute(select(User).where(User.email == user_data.email))
        existing_user = result.scalar_one_or_none()
        
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered",
            )
        
        # Verify client if provided
        if client_id:
            result = await db.execute(select(Client).where(Client.id == client_id))
            if not result.scalar_one_or_none():
                 raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Client not found",
                )

        # Create new user
        user = User(
            email=user_data.email,
            full_name=user_data.full_name,
            hashed_password=get_password_hash(user_data.password),
            client_id=client_id,
        )
        
        db.add(user)
        await db.commit()
        await db.refresh(user)
        
        return user

    @staticmethod
    async def authenticate_user(db: AsyncSession, login_data: LoginRequest) -> Token:
        """
        Authenticate a user and return JWT tokens.
        
        Args:
            db: Database session
            login_data: Login credentials
            
        Returns:
            JWT tokens
            
        Raises:
            HTTPException: If credentials are invalid
        """
        # Fetch user
        result = await db.execute(select(User).where(User.email == login_data.email))
        user = result.scalar_one_or_none()
        
        if not user or not verify_password(login_data.password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Inactive user",
            )
        
        # Create tokens
        access_token = create_access_token(subject=str(user.id))
        refresh_token = create_refresh_token(subject=str(user.id))
        
        return Token(
            access_token=access_token,
            refresh_token=refresh_token,
        )

    @staticmethod
    async def refresh_access_token(db: AsyncSession, refresh_token: str) -> Token:
        """
        Refresh access token using refresh token.
        
        Args:
            db: Database session
            refresh_token: Refresh token
            
        Returns:
            New JWT tokens
            
        Raises:
            HTTPException: If refresh token is invalid
        """
        payload = decode_token(refresh_token)
        
        if payload is None or payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )
        
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )
        
        # Fetch user
        result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
        user = result.scalar_one_or_none()
        
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive",
            )
        
        # Create new tokens
        access_token = create_access_token(subject=str(user.id))
        new_refresh_token = create_refresh_token(subject=str(user.id))
        
        return Token(
            access_token=access_token,
            refresh_token=new_refresh_token,
        )

    @staticmethod
    async def get_user_by_id(db: AsyncSession, user_id: uuid.UUID) -> User | None:
        """Get user by ID."""
        result = await db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_users(db: AsyncSession, skip: int = 0, limit: int = 100) -> list[User]:
        """Get list of users."""
        result = await db.execute(
        select(User)
        .options(
            selectinload(User.roles),
            selectinload(User.client),
        )
        .offset(skip)
        .limit(limit)
        )
        return result.scalars().all()

    @staticmethod
    async def update_user(
        db: AsyncSession, user_id: uuid.UUID, user_data: UserUpdate
    ) -> User:
        """
        Update user information.
        
        Args:
            db: Database session
            user_id: User ID
            user_data: Update data
            
        Returns:
            Updated user
            
        Raises:
            HTTPException: If user not found
        """
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )
        
        # Update fields
        update_data = user_data.model_dump(exclude_unset=True)
        
        if "password" in update_data:
            update_data["hashed_password"] = get_password_hash(update_data.pop("password"))
        
        for field, value in update_data.items():
            setattr(user, field, value)
        
        await db.commit()
        await db.refresh(user)
        
        return user

    @staticmethod
    async def delete_user(db: AsyncSession, user_id: uuid.UUID) -> None:
        """Delete a user."""
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )
        
        await db.delete(user)
        await db.commit()

    @staticmethod
    async def assign_roles(
        db: AsyncSession, user_id: uuid.UUID, role_ids: list[uuid.UUID]
    ) -> User:
        """Assign roles to a user."""
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )
        
        # Fetch roles
        result = await db.execute(select(Role).where(Role.id.in_(role_ids)))
        roles = list(result.scalars().all())
        
        user.roles = roles
        await db.commit()
        await db.refresh(user)
        
        return user
    
    @staticmethod
    async def upload_user_profile(
        db: AsyncSession, user_id: uuid.UUID, file: UploadFile
    ) -> User:
        """
        Upload/Update user profile.
        
        Args:
            db: Database session
            user_id: User ID
            file: profile
            
        Returns:
            string
            
        Raises:
            HTTPException: If user not found
        """
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )
        
        client_id = user.client_id

        blob_url = await upload_profile_image(file, client_id, str(user.id))

        file_metadata = {
                    "filename": file.filename,
                    "blob_url": blob_url,
                    "client_id": client_id,
                    "size": file.size,
                    "content_type": file.content_type,
            }
        user.profile_file = file_metadata
        await db.commit()
        await db.refresh(user)

        return {
            "message": "Profile image uploaded successfully",
            "userId": user.id,
            "blob_url": blob_url,
        }
    
    @staticmethod
    async def get_user_profile(
        db: AsyncSession, user_id: uuid.UUID
    ) -> User:
        """
        Upload/Update user profile.
        
        Args:
            db: Database session
            user_id: User ID
            file: profile
            
        Returns:
            string
            
        Raises:
            HTTPException: If user not found
        """
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )
        profile_file = user.profile_file
        blob_url = ''
        if profile_file and profile_file.get("blob_url"):
            blob_url = generate_view_sas(profile_file["blob_url"])

        return {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "blob_url": blob_url,
        }
    
    #profile
    @staticmethod
    async def create_client_profile(db: AsyncSession, client_id: uuid.UUID, profile_data: ProfileCreate):
        profile = Profile(
            name=profile_data.name,
            access_config=profile_data.access_config,
            credentials=profile_data.credentials,
            client_id=client_id,
        )
        db.add(profile)

        await db.commit()
        await db.refresh(profile)
        return profile

    @staticmethod
    async def update_profile(db: AsyncSession, client_id: uuid.UUID, profile_id: uuid.UUID, payload: ProfileUpdate):
        data = await db.execute(
            select(Profile).where(Profile.id == profile_id, Profile.client_id == client_id)
        )
        profile = data.scalar_one_or_none()
        if not profile:
            raise HTTPException(status_code=404, detail="Profile not found")

        update_data = payload.model_dump(exclude_unset=True)

        for key, value in update_data.items():
            setattr(profile, key, value)

        await db.commit()
        await db.refresh(profile)

        return profile
    
    @staticmethod
    async def delete_profile(db: AsyncSession, client_id: uuid.UUID, profile_id: uuid.UUID):
        data = await db.execute(
            select(Profile).where(Profile.id == profile_id, Profile.client_id == client_id)
        )
        profile = data.scalar_one_or_none()
        if not profile:
            raise HTTPException(status_code=404, detail="Profile not found")

        await db.delete(profile)
        await db.commit()

        return {"id": profile_id, "message": "Profile deleted successfully"}
        
    @staticmethod
    async def get_client_profiles(db: AsyncSession, client_id: uuid.UUID):
        result = await db.execute(select(Profile).where(Profile.client_id == client_id))
        profiles = list(result.scalars().all())

        return profiles

    @staticmethod
    async def get_client_profile_by_id(db: AsyncSession, client_id: uuid.UUID, profile_id: uuid.UUID):
        data = await db.execute(
            select(Profile).where(Profile.id == profile_id, Profile.client_id == client_id)
        )
        profile = data.scalar_one_or_none()
        if not profile:
            raise HTTPException(status_code=404, detail="Profile not found")
        return profile

    @staticmethod
    async def assign_profile_to_user(db: AsyncSession, client_id: uuid.UUID, user_id: uuid.UUID, profile_id: uuid.UUID):
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        data = await db.execute(select(Profile).where(Profile.id == profile_id))
        profile = data.scalar_one_or_none()

        if not user or not profile:
            raise HTTPException(status_code=404, detail="User or Profile not found")

        # Ensure same client
        if user.client_id != client_id or profile.client_id != client_id:
             raise HTTPException(status_code=403, detail="Cross-client access denied")

        user.profiles.append(profile)

        await db.commit()

        return {"message": "Profile assigned successfully"}

    @staticmethod
    async def get_user_profiles(db: AsyncSession, user_id: uuid.UUID, client_id: uuid.UUID):
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()

        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        if user.client_id != client_id:
            raise HTTPException(status_code=403, detail="Unauthorized")

        return {
            "userId": user_id,
            "profiles": user.profiles
        }


class RoleService:
    """Service for role operations."""

    @staticmethod
    async def create_role(db: AsyncSession, role_data: RoleCreate) -> Role:
        """Create a new role."""
        # Check if role name already exists
        result = await db.execute(select(Role).where(Role.name == role_data.name))
        existing_role = result.scalar_one_or_none()
        
        if existing_role:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Role name already exists",
            )
        
        # Create role
        role = Role(
            name=role_data.name,
            description=role_data.description,
        )
        
        # Assign permissions
        if role_data.permission_ids:
            result = await db.execute(
                select(Permission).where(Permission.id.in_(role_data.permission_ids))
            )
            permissions = list(result.scalars().all())
            role.permissions = permissions
        
        db.add(role)
        await db.commit()
        await db.refresh(role)
        
        return role

    @staticmethod
    async def get_roles(db: AsyncSession) -> list[Role]:
        """Get all roles."""
        result = await db.execute(select(Role))
        return list(result.scalars().all())

    @staticmethod
    async def get_role_by_id(db: AsyncSession, role_id: uuid.UUID) -> Role | None:
        """Get role by ID."""
        result = await db.execute(select(Role).where(Role.id == role_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def update_role(
        db: AsyncSession, role_id: uuid.UUID, role_data: RoleUpdate
    ) -> Role:
        """Update a role."""
        result = await db.execute(select(Role).where(Role.id == role_id))
        role = result.scalar_one_or_none()
        
        if not role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Role not found",
            )
        
        # Update fields
        update_data = role_data.model_dump(exclude_unset=True)
        
        if "permission_ids" in update_data:
            permission_ids = update_data.pop("permission_ids")
            result = await db.execute(
                select(Permission).where(Permission.id.in_(permission_ids))
            )
            permissions = list(result.scalars().all())
            role.permissions = permissions
        
        for field, value in update_data.items():
            setattr(role, field, value)
        
        await db.commit()
        await db.refresh(role)
        
        return role

    @staticmethod
    async def delete_role(db: AsyncSession, role_id: uuid.UUID) -> None:
        """Delete a role."""
        result = await db.execute(select(Role).where(Role.id == role_id))
        role = result.scalar_one_or_none()
        
        if not role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Role not found",
            )
        
        await db.delete(role)
        await db.commit()


class PermissionService:
    """Service for permission operations."""

    @staticmethod
    async def create_permission(db: AsyncSession, permission_data: PermissionCreate) -> Permission:
        """Create a new permission."""
        permission = Permission(
            resource=permission_data.resource,
            action=permission_data.action,
            description=permission_data.description,
        )
        
        db.add(permission)
        await db.commit()
        await db.refresh(permission)
        
        return permission

    @staticmethod
    async def get_permissions(db: AsyncSession) -> list[Permission]:
        """Get all permissions."""
        result = await db.execute(select(Permission))
        return list(result.scalars().all())


class ClientService:
    """Service for client operations."""

    @staticmethod
    async def create_client(db: AsyncSession, client_data: ClientCreate) -> Client:
        """Create a new client."""
        # Check if slug exists
        result = await db.execute(select(Client).where(Client.slug == client_data.slug))
        if result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Client slug already exists",
            )

        client = Client(
            name=client_data.name,
            slug=client_data.slug,
            is_active=client_data.is_active,
        )

        db.add(client)
        await db.commit()
        await db.refresh(client)
        return client

    @staticmethod
    async def get_clients(db: AsyncSession, skip: int = 0, limit: int = 100) -> list[Client]:
        """Get all clients."""
        result = await db.execute(select(Client).offset(skip).limit(limit))
        return list(result.scalars().all())

    @staticmethod
    async def get_client_by_id(db: AsyncSession, client_id: uuid.UUID) -> Client | None:
        """Get client by ID."""
        result = await db.execute(select(Client).where(Client.id == client_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def update_client(
        db: AsyncSession, client_id: uuid.UUID, client_data: ClientUpdate
    ) -> Client:
        """Update a client."""
        result = await db.execute(select(Client).where(Client.id == client_id))
        client = result.scalar_one_or_none()
        
        if not client:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Client not found",
            )

        update_data = client_data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(client, field, value)

        await db.commit()
        await db.refresh(client)
        return client

    @staticmethod
    async def delete_client(db: AsyncSession, client_id: uuid.UUID) -> None:
        """Delete a client."""
        result = await db.execute(select(Client).where(Client.id == client_id))
        client = result.scalar_one_or_none()
        
        if not client:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Client not found",
            )

        await db.delete(client)
        await db.commit()
