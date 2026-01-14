import asyncio
import sys
import uuid
import logging
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from app.database import AsyncSessionLocal
from app.auth.models import User, Role, Client
from app.auth.service import AuthService, ClientService, RoleService
from app.auth.schemas import UserCreate, ClientCreate, ClientUpdate, RoleCreate
from sqlalchemy import select, delete

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def verify_client_management():
    async with AsyncSessionLocal() as db:
        logger.info("Starting verification...")

        # 1. Cleanup previous test data
        logger.info("Cleaning up...")
        await db.execute(delete(User).where(User.email.in_(["clientadmin@example.com", "user@example.com"])))
        await db.execute(delete(Client).where(Client.slug == "test-client"))
        await db.commit()

        # 2. Setup: Ensure Roles Exist
        logger.info("Ensuring roles exist...")
        roles = ["superadmin", "clientadmin", "admin", "user"]
        db_roles = {}
        for role_name in roles:
            role = await db.execute(select(Role).where(Role.name == role_name))
            role = role.scalar_one_or_none()
            if not role:
                logger.info(f"Creating role {role_name}")
                role = await RoleService.create_role(db, RoleCreate(name=role_name))
            db_roles[role_name] = role

        # 3. Superadmin Action: Create Client
        logger.info("Testing: Superadmin creating Client...")
        client_data = ClientCreate(name="Test Client", slug="test-client")
        client = await ClientService.create_client(db, client_data)
        assert client.id is not None
        assert client.name == "Test Client"
        logger.info("✅ Client created successfully")

        # 4. Superadmin Action: Create Client Admin
        logger.info("Testing: Superadmin creating Client Admin...")
        admin_data = UserCreate(
            email="clientadmin@example.com",
            password="password123",
            full_name="Client Admin",
            client_id=client.id
        )
        # Directly using service (simulating superadmin power)
        client_admin = await AuthService.register_user(db, admin_data, client.id)
        
        # Assign 'clientadmin' role
        await AuthService.assign_roles(db, client_admin.id, [db_roles["clientadmin"].id])
        logger.info("✅ Client Admin created and role assigned")

        # 5. Client Admin Action: Create User (Simulated)
        logger.info("Testing: Client Admin creating User...")
        # Verify permission check logic (simulating what router does)
        # Client Admin trying to create user for THEIR client
        user_data = UserCreate(
            email="user@example.com",
            password="password123",
            full_name="Test User",
            client_id=client.id 
        )
        
        # In router, we'd check:
        # if current_user.client_id != target_client_id: raise Forbidden
        
        # Simulating the service call which is allowed if logic passes
        user = await AuthService.register_user(db, user_data, client.id)
        assert user.client_id == client.id
        logger.info("✅ User created for client successfully")

        # 6. Verify Relationships
        await db.refresh(client)
        # Using selectin load or explicit query to verify users
        # updated_client = await ClientService.get_client_by_id(db, client.id)
        # users = updated_client.users # might need lazy loading
        
        result = await db.execute(select(User).where(User.client_id == client.id))
        client_users = result.scalars().all()
        assert len(client_users) >= 2 # Admin + User
        logger.info(f"✅ Client has {len(client_users)} users")

        logger.info("Verification Complete!")

if __name__ == "__main__":
    asyncio.run(verify_client_management())
