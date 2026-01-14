"""Verification script for analytics endpoints."""

import asyncio
from datetime import date, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.analytics.models import MarketingMetric
from app.config import get_settings
from app.database import Base
from app.auth.models import User, Role, Permission
from app.auth.jwt import create_access_token

# Mock authentication
async def get_auth_token(session: AsyncSession):
    # Create user if not exists
    result = await session.execute(select(User).where(User.email == "analyst@example.com"))
    user = result.scalar_one_or_none()
    
    if not user:
        # Get analyst role
        result = await session.execute(select(Role).where(Role.name == "analyst"))
        role = result.scalar_one_or_none()
        
        # If role doesn't exist, create it (should exist from init_db, but just in case)
        if not role:
            role = Role(name="analyst", description="Analyst role")
            session.add(role)
            await session.flush()
            
        user = User(
            email="analyst@example.com",
            full_name="Test Analyst",
            hashed_password="hashed_password",
            is_active=True
        )
        user.roles.append(role)
        session.add(user)
        await session.commit()
        print("Created test analyst user")
        
    print(f"User ID: {user.id}")
    return create_access_token(str(user.id))

async def create_mock_data(session: AsyncSession):
    """Create mock marketing metrics."""
    today = date.today()
    
    # Clear existing data
    from sqlalchemy import text
    await session.execute(text("TRUNCATE TABLE marketing_metrics"))
    await session.commit()
    print("Cleared existing data")
    
    metrics = []
    # Create 60 days of data (to ensure we have previous period data for comparison)
    # 30 days of "previous period" + 30 days of "current period"
    start_date = today - timedelta(days=59)
    
    for i in range(60):
        current_date = start_date + timedelta(days=i)
        
        # Facebook Campaign
        metrics.append(MarketingMetric(
            source="facebook_ads",
            metric_type="impressions",
            value=1000 + (i * 10),
            date=current_date,
            dimensions={
                "campaign_id": "fb_camp_1", 
                "campaign_name": "Summer Sale",
                "ad_group_id": "ag_1"
            }
        ))
        metrics.append(MarketingMetric(
            source="facebook_ads",
            metric_type="clicks",
            value=100 + i,
            date=current_date,
            dimensions={
                "campaign_id": "fb_camp_1", 
                "campaign_name": "Summer Sale",
                "ad_group_id": "ag_1"
            }
        ))
        metrics.append(MarketingMetric(
            source="facebook_ads",
            metric_type="cost",
            value=50.0 + (i * 0.5),
            date=current_date,
            dimensions={
                "campaign_id": "fb_camp_1", 
                "campaign_name": "Summer Sale",
                "ad_group_id": "ag_1"
            }
        ))
        
        # Google Campaign
        metrics.append(MarketingMetric(
            source="google_ads",
            metric_type="impressions",
            value=2000 + (i * 20),
            date=current_date,
            dimensions={
                "campaign_id": "goo_camp_1", 
                "campaign_name": "Brand Awareness",
                "ad_group_id": "ag_2"
            }
        ))
        metrics.append(MarketingMetric(
            source="google_ads",
            metric_type="clicks",
            value=200 + (i * 2),
            date=current_date,
            dimensions={
                "campaign_id": "goo_camp_1", 
                "campaign_name": "Brand Awareness",
                "ad_group_id": "ag_2"
            }
        ))
        metrics.append(MarketingMetric(
            source="google_ads",
            metric_type="cost",
            value=150.0 + i,
            date=current_date,
            dimensions={
                "campaign_id": "goo_camp_1", 
                "campaign_name": "Brand Awareness",
                "ad_group_id": "ag_2"
            }
        ))

        metrics.append(MarketingMetric(
            source="google_ads",
            metric_type="conversions",
            value=10.0 + (i * 0.5),
            date=current_date,
            dimensions={
                "campaign_id": "goo_camp_1", 
                "campaign_name": "Brand Awareness",
                "ad_group_id": "ag_2"
            }
        ))
        metrics.append(MarketingMetric(
            source="google_ads",
            metric_type="revenue",
            value=500.0 + (i * 10),
            date=current_date,
            dimensions={
                "campaign_id": "goo_camp_1", 
                "campaign_name": "Brand Awareness",
                "ad_group_id": "ag_2"
            }
        ))

    session.add_all(metrics)
    await session.commit()
    print(f"Created {len(metrics)} mock metric records")

async def create_partition(session: AsyncSession):
    """Create default partition for marketing_metrics."""
    from sqlalchemy import text
    try:
        await session.execute(text(
            "CREATE TABLE IF NOT EXISTS marketing_metrics_default "
            "PARTITION OF marketing_metrics DEFAULT"
        ))
        await session.commit()
        print("Created default partition for marketing_metrics")
    except Exception as e:
        print(f"Error creating partition: {e}")
        await session.rollback()

async def verify_endpoints():
    """Verify analytics API endpoints."""
    settings = get_settings()
    
    # Setup database
    engine = create_async_engine(str(settings.database_url))
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        # Ensure partition exists
        await create_partition(session)
        
        # Create mock data
        await create_mock_data(session)
        
        # Create user with analyst role
        token = await get_auth_token(session)
        headers = {"Authorization": f"Bearer {token}"}
        
        async with AsyncClient(base_url="http://localhost:8000", timeout=30.0) as client:
            print("\n--- Testing /analytics/dashboard ---")
            response = await client.get("/api/v1/analytics/dashboard", headers=headers)
            print(f"Status: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                print(f"Total Spend: {data['total_spend']}")
                print(f"Total Clicks: {data['total_clicks']}")
                print(f"ROAS: {data['roas']:.2f}")
                print(f"CPM: {data['cpm']:.2f}")
                print(f"AOV: {data['aov']:.2f}")
                
                if data.get('previous_period_comparison'):
                    print("Previous Period Comparison available:")
                    comp = data['previous_period_comparison']
                    print(f"  Spend Change: {comp['spend']['percentage']:.2f}%")
                    print(f"  Revenue Change: {comp['revenue']['percentage']:.2f}%")
                else:
                    print("No Previous Period Comparison Data")
            else:
                print(f"Error: {response.text}")

            print("\n--- Testing /analytics/trend ---")
            response = await client.get("/api/v1/analytics/trend?interval=day", headers=headers)
            print(f"Status: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                print(f"Data points: {len(data['data'])}")
                if data['data']:
                    print(f"First point: {data['data'][0]}")

            print("\n--- Testing /analytics/platforms ---")
            response = await client.get(
                "/api/v1/analytics/platforms",
                headers={"Authorization": f"Bearer {token}"}
            )
            print(f"Status: {response.status_code}")
            if response.status_code == 200:
                platforms = response.json()
                print(f"Platforms found: {len(platforms)}")
                for p in platforms:
                    print(f"- {p['platform']}: Spend=${p['spend']:.2f}, ROAS={p['roas']:.2f}")
            else:
                print(f"Error: {response.text}")

            print("\n--- Testing /analytics/campaigns (Sorted by ROAS) ---")
            response = await client.get(
                "/api/v1/analytics/campaigns?sort_by=roas&order=desc&limit=5",
                headers={"Authorization": f"Bearer {token}"}
            )
            print(f"Status: {response.status_code}")
            if response.status_code == 200:
                campaigns = response.json()
                print(f"Campaigns found: {len(campaigns)}")
                for i, c in enumerate(campaigns):
                    print(f"{i+1}. {c['campaign_name']} ({c['source']})")
                    print(f"   Spend=${c['spend']:.2f}, ROAS={c['roas']:.2f}")
            else:
                print(f"Error: {response.text}")

            print("\n--- Testing /analytics/campaigns (Filtered by Source and ID) ---")
            # Filter for Facebook Ads AND specifically the "summer_sale" campaign
            response = await client.get(
                "/api/v1/analytics/campaigns?sources=facebook_ads&campaign_ids=fb_camp_1",
                headers={"Authorization": f"Bearer {token}"}
            )
            print(f"Status: {response.status_code}")
            if response.status_code == 200:
                campaigns = response.json()
                print(f"Campaigns found: {len(campaigns)}")
                for c in campaigns:
                    print(f"- {c['campaign_name']} ({c['source']})")
            else:
                print(f"Error: {response.text}")

            print("\n--- Testing /analytics/campaigns ---")
            response = await client.get("/api/v1/analytics/campaigns", headers=headers)
            print(f"Status: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                print(f"Campaigns found: {len(data)}")
                for camp in data:
                    print(f"- {camp['campaign_name']} ({camp['source']}): Spend=${camp['spend']}")

if __name__ == "__main__":
    asyncio.run(verify_endpoints())
