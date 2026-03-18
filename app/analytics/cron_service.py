import asyncio
import os
from datetime import date, datetime, timedelta
import pytz
from sqlalchemy import select, update as sa_update
from sqlalchemy.orm import selectinload

from app.analytics.service import AnalyticsService
from app.auth.models import Client, Profile
from app.config import get_settings
from app.database import AsyncSessionLocal
from app.integrations.factory import IntegrationFactory
from app.analytics.schemas import AnalyticsComputeRequest
from app.logging_config import get_logger
from dateutil.relativedelta import relativedelta

logger = get_logger(__name__)
settings = get_settings()

IST = pytz.timezone("Asia/Kolkata")

def get_yesterday_dates():
    now = datetime.now(IST)
    yesterday = now.date() - timedelta(days=1)
    return yesterday.isoformat(), yesterday.isoformat()

def generate_calendar_month_ranges(start_date: date, end_date: date):
    ranges = []
    current = start_date.replace(day=1)
    while current <= end_date:
        month_start = current
        month_end = (current + relativedelta(months=1)) - relativedelta(days=1)
        if month_end > end_date:
            month_end = end_date
        ranges.append((month_start, month_end))
        current = current + relativedelta(months=1)
    return ranges

async def sync_all_profiles():
    """
    Periodic task to sync all active profiles for all enabled platforms.
    """
    start_date_str, end_date_str = get_yesterday_dates()
    
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Client)
            .where(Client.is_active == True)
            .options(selectinload(Client.profiles))
        )
        clients = result.scalars().unique().all()
        
        for client in clients:
            for profile in client.profiles:
                if not profile.is_active or not profile.credentials:
                    continue
                
                # Check for enabled platforms in credentials
                platforms = []
                if profile.credentials.get("is_google_active"):
                    platforms.append("google_analytics")
                if profile.credentials.get("is_facebook_active"):
                    platforms.append("facebook_ads")
                
                for platform in platforms:
                    # In production, this should enqueue a Celery task
                    # from app.tasks.sync_tasks import run_platform_sync
                    # run_platform_sync.delay(profile.id, platform, start_date_str, end_date_str)
                    
                    # For now, keeping it async for internal calls
                    await sync_platform_data(profile.id, platform, start_date_str, end_date_str)

async def sync_platform_data(profile_id: str, platform: str, start_date: str, end_date: str):
    """
    Sync data for a specific profile and platform for a date range.
    """
    async with AsyncSessionLocal() as session:
        profile = await session.get(Profile, profile_id)
        if not profile:
            logger.error(f"Profile {profile_id} not found")
            return

        try:
            strategy = IntegrationFactory.get_strategy(platform, profile.credentials)
            is_valid, error = strategy.validate_credentials()
            if not is_valid:
                logger.warning(f"Invalid credentials for {platform} on profile {profile.id}: {error}")
                return

            # Note: run_analytics currently handles its own session. 
            # We pass a payload that matches its expectations.
            from app.analytics.cron_service import run_analytics
            payload = AnalyticsComputeRequest(
                source_type=platform,
                metrics=['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov'],
                account_id=str(profile.client_id),
                credentials=profile.credentials,
                profile_id=str(profile.id),
                filters={
                    "start_date": start_date,
                    "end_date": end_date,
                }
            )
            await run_analytics(payload)
            logger.info(f"Successfully synced {platform} for profile {profile.id}")

        except Exception as e:
            logger.error(f"Error syncing {platform} for profile {profile.id}: {str(e)}")

async def sync_platform_history(profile_id: str, platform: str):
    """
    Platform-agnostic historical data backfill orchestrator.
    """
    async with AsyncSessionLocal() as session:
        profile = await session.get(Profile, profile_id)
        if not profile:
            return

        platform_sync_field = f"{platform.split('_')[0]}_last_synced_at"
        backfill_field = f"{platform.split('_')[0]}_backfill_completed"
        
        # Mapping for special cases in field names
        if platform == "google_analytics":
            platform_sync_field = "google_last_synced_at"
            backfill_field = "google_backfill_completed"

        try:
            strategy = IntegrationFactory.get_strategy(platform, profile.credentials)
            is_valid, error = strategy.validate_credentials()
            if not is_valid:
                logger.error(f"Backfill aborted: {error}")
                return

            authenticated = await strategy.authenticate()
            if not authenticated:
                logger.error(f"Backfill aborted: Authentication failed for {platform}")
                return

            today = datetime.utcnow().date()
            
            # 1. Backfill Phase
            if not getattr(profile, backfill_field, False):
                two_years_ago = today - relativedelta(years=2)
                start_date = max(profile.campaign_start_date or two_years_ago, two_years_ago)
                
                # Ensure field exists before setting
                if hasattr(profile, platform_sync_field):
                    setattr(profile, platform_sync_field, None)
                    await session.commit()

                monthly_ranges = generate_calendar_month_ranges(start_date, today)
                backfill_failed = False

                for m_start, m_end in monthly_ranges:
                    try:
                        await sync_platform_data(profile.id, platform, m_start.isoformat(), m_end.isoformat())
                        if hasattr(profile, platform_sync_field):
                            setattr(profile, platform_sync_field, m_end)
                            await session.commit()
                    except Exception as e:
                        logger.error(f"Month {m_start} failed for {platform}: {str(e)}")
                        backfill_failed = True

                if not backfill_failed and hasattr(profile, backfill_field):
                    await session.execute(
                        sa_update(Profile).where(Profile.id == profile.id).values({backfill_field: True})
                    )
                    await session.commit()
                    logger.info(f"Backfill completed for {platform}")

            # 2. Incremental Sync Phase
            last_sync = getattr(profile, platform_sync_field, today) or today
            incremental_start = last_sync + timedelta(days=1)
            
            if incremental_start <= today:
                await sync_platform_data(profile.id, platform, incremental_start.isoformat(), today.isoformat())
                if hasattr(profile, platform_sync_field):
                    setattr(profile, platform_sync_field, today)
                    await session.commit()

        except Exception as e:
            logger.error(f"Top-level error in historical sync for {platform}: {str(e)}", exc_info=True)
