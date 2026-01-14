"""Database initialization script."""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select

from app.auth.jwt import get_password_hash
from app.auth.models import Permission, Role, User
from app.database import AsyncSessionLocal, engine, Base
from app.logging_config import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)


async def create_tables():
    """Create all database tables."""
    logger.info("Creating database tables...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created successfully")


async def create_default_permissions():
    """Create default permissions."""
    logger.info("Creating default permissions...")
    
    async with AsyncSessionLocal() as session:
        permissions_data = [
            # Reports permissions
            {"resource": "reports", "action": "read", "description": "Read reports"},
            {"resource": "reports", "action": "write", "description": "Create/update reports"},
            {"resource": "reports", "action": "delete", "description": "Delete reports"},
            # Dashboards permissions
            {"resource": "dashboards", "action": "read", "description": "Read dashboards"},
            {"resource": "dashboards", "action": "write", "description": "Create/update dashboards"},
            {"resource": "dashboards", "action": "delete", "description": "Delete dashboards"},
            # Integrations permissions
            {"resource": "integrations", "action": "read", "description": "View integrations"},
            {"resource": "integrations", "action": "write", "description": "Configure integrations"},
            # Users permissions
            {"resource": "users", "action": "read", "description": "View users"},
            {"resource": "users", "action": "write", "description": "Manage users"},
            {"resource": "users", "action": "delete", "description": "Delete users"},
        ]
        
        for perm_data in permissions_data:
            # Check if permission exists
            result = await session.execute(
                select(Permission).where(
                    Permission.resource == perm_data["resource"],
                    Permission.action == perm_data["action"],
                )
            )
            existing = result.scalar_one_or_none()
            
            if not existing:
                permission = Permission(**perm_data)
                session.add(permission)
        
        await session.commit()
        logger.info("Default permissions created")


async def create_default_roles():
    """Create default roles with permissions."""
    logger.info("Creating default roles...")
    
    async with AsyncSessionLocal() as session:
        # Get all permissions
        result = await session.execute(select(Permission))
        all_permissions = list(result.scalars().all())
        
        # Admin role - all permissions
        result = await session.execute(select(Role).where(Role.name == "admin"))
        admin_role = result.scalar_one_or_none()
        
        if not admin_role:
            admin_role = Role(
                name="admin",
                description="Administrator with full access",
            )
            admin_role.permissions = all_permissions
            session.add(admin_role)
        
        # Analyst role - read/write reports and dashboards
        result = await session.execute(select(Role).where(Role.name == "analyst"))
        analyst_role = result.scalar_one_or_none()
        
        if not analyst_role:
            analyst_permissions = [
                p for p in all_permissions
                if p.resource in ["reports", "dashboards", "integrations"]
                and p.action in ["read", "write"]
            ]
            analyst_role = Role(
                name="analyst",
                description="Marketing analyst with read/write access to reports",
            )
            analyst_role.permissions = analyst_permissions
            session.add(analyst_role)
        
        # Viewer role - read only
        result = await session.execute(select(Role).where(Role.name == "viewer"))
        viewer_role = result.scalar_one_or_none()
        
        if not viewer_role:
            viewer_permissions = [
                p for p in all_permissions
                if p.action == "read"
            ]
            viewer_role = Role(
                name="viewer",
                description="Read-only access",
            )
            viewer_role.permissions = viewer_permissions
            session.add(viewer_role)
        
        await session.commit()
        logger.info("Default roles created")


async def create_admin_user():
    """Create default admin user."""
    logger.info("Creating admin user...")
    
    async with AsyncSessionLocal() as session:
        # Check if admin exists
        result = await session.execute(
            select(User).where(User.email == "admin@markops.com")
        )
        existing_admin = result.scalar_one_or_none()
        
        if not existing_admin:
            # Get admin role
            result = await session.execute(select(Role).where(Role.name == "admin"))
            admin_role = result.scalar_one_or_none()
            
            admin_user = User(
                email="admin@markops.com",
                full_name="Admin User",
                hashed_password=get_password_hash("admin123"),  # Change in production!
                is_active=True,
                is_superuser=True,
            )
            
            if admin_role:
                admin_user.roles = [admin_role]
            
            session.add(admin_user)
            await session.commit()
            
            logger.info("Admin user created: admin@markops.com / admin123")
            logger.warning("IMPORTANT: Change the admin password immediately!")
        else:
            logger.info("Admin user already exists")


async def main():
    """Run database initialization."""
    try:
        await create_tables()
        await create_default_permissions()
        await create_default_roles()
        await create_admin_user()
        
        logger.info("Database initialization completed successfully!")
        logger.info("You can now start the application")
        
    except Exception as e:
        logger.error("Database initialization failed", error=str(e))
        raise


if __name__ == "__main__":
    asyncio.run(main())
