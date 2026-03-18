import asyncio
import os
from datetime import date, datetime, timedelta
import uuid
import pandas as pd
import pytz
from sqlalchemy import UUID, select, update as sa_update
from sqlalchemy.orm import selectinload

from app.analytics.metric_registry import METRIC_REGISTRY
from app.analytics.processors.metrics import MetricsCalculator
from app.analytics.schemas import AnalyticsComputeRequest
from app.analytics.service import AnalyticsService
from app.auth.models import Client, Profile
from app.config import get_settings
from app.database import AsyncSessionLocal
from sqlalchemy.ext.asyncio import AsyncSession
from app.integrations.facebook_ads.client import FacebookAdsClient
from app.integrations.google_ads.client import GoogleAdsClient
from app.tasks.analytics_source import FileAnalyticsSource
from app.analytics.excel_utils import normalize_columns
from app.utils.blob_storage import upload_file_to_blob
from dateutil.relativedelta import relativedelta
from app.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()

IST = pytz.timezone("Asia/Kolkata")

MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds

# Required Google Ads credential keys
REQUIRED_GOOGLE_CREDENTIALS = [
    "GOOGLE_ADS_CUSTOMER_ID",
    "GOOGLE_ADS_DEVELOPER_TOKEN",
    "GOOGLE_ADS_CLIENT_ID",
    "GOOGLE_ADS_CLIENT_SECRET",
    "GOOGLE_ADS_REFRESH_TOKEN",
]

# Required Facebook Ads credential keys
REQUIRED_FACEBOOK_CREDENTIALS = [
    "FACEBOOK_APP_ID",
    "FACEBOOK_APP_SECRET",
    "FACEBOOK_ACCESS_TOKEN",
]

def validate_google_credentials(credentials: dict) -> tuple[bool, str]:
    """
    Validate that all required Google Ads credentials are present.
    
    Args:
        credentials: Credentials dictionary
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not credentials:
        return False, "Credentials are empty"
    
    missing_keys = [key for key in REQUIRED_GOOGLE_CREDENTIALS if key not in credentials]
    if missing_keys:
        return False, f"Missing required keys: {', '.join(missing_keys)}"
    
    return True, ""

def validate_facebook_credentials(credentials: dict) -> tuple[bool, str]:
    """
    Validate that all required Facebook Ads credentials are present.
    
    Args:
        credentials: Credentials dictionary
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not credentials:
        return False, "Credentials are empty"
    
    missing_keys = [key for key in REQUIRED_FACEBOOK_CREDENTIALS if key not in credentials]
    if missing_keys:
        return False, f"Missing required keys: {', '.join(missing_keys)}"
    
    return True, ""

def get_yesterday_dates():
    now = datetime.now(IST)
    yesterday = now.date() - timedelta(days=1)

    return yesterday.isoformat(), yesterday.isoformat()

def generate_calendar_month_ranges(start_date, end_date):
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

def generate_calendar_year_ranges(start_date: date, end_date: date):
    ranges = []

    current = start_date.replace(month=1, day=1)

    while current <= end_date:
        year_start = current
        year_end = current.replace(month=12, day=31)

        if year_end > end_date:
            year_end = end_date

        ranges.append((year_start, year_end))

        current = current.replace(year=current.year + 1)

    return ranges

async def fetch_google_analytics_data():
    try:
        logger.info("Running GA fetch at:", datetime.utcnow())
        start_date, end_date = get_yesterday_dates()
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Client)
                .where(Client.is_active == True)
                .options(selectinload(Client.profiles))
            )

            clients = result.scalars().unique().all()
            for client in clients:
                for profile in client.profiles:
                    if not profile.is_active:
                        continue

                    if not profile.credentials:
                        continue

                    is_google_verified = profile.credentials.get("is_google_verified")

                    if not is_google_verified:
                        continue

                    account_id = client.id

                    if not account_id:
                        continue

                    payload = AnalyticsComputeRequest(
                        source_type="google_analytics",
                        metrics=['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov'],
                        account_id=str(account_id),
                        credentials=profile.credentials,
                        profile_id=str(profile.id),
                        filters={
                            "start_date": start_date,
                            "end_date": end_date,
                        }
                    )

                    await run_analytics(payload)

                    logger.info(
                        f"GA fetched for client={client.name}, profile={profile.name}"
                    )
        logger.info("Google Analytics data fetched successfully")

    except Exception as e:
        logger.error(f"Error in GA cron job: {str(e)}")

async def fetch_google_analytics_data_history(target_profile_id: str = None):
    """
    Fetch and populate historical Google Analytics data for all active profiles.
    
    This function performs:
    1. Initial backfill: Fetches data from campaign_start_date (or 2 years ago) to today
    2. Incremental sync: Fetches data from last_synced_at to today
    
    Features:
    - Pre-flight credential validation (fail fast)
    - Per-profile error isolation (one profile's failure doesn't affect others)
    - Month-level error resilience during backfill
    - Comprehensive logging and summary tracking
    
    Args:
        target_profile_id: Optional profile ID to sync only that profile
    """
    
    # Tracking metrics
    stats = {
        "total_profiles": 0,
        "profiles_skipped": 0,
        "profiles_succeeded": 0,
        "profiles_failed": 0,
        "months_processed": 0,
        "months_failed": 0,
    }
    
    try:
        logger.info(f"Starting GA historical data sync at {datetime.utcnow()}")

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Client)
                .where(Client.is_active)
                .options(selectinload(Client.profiles))
            )

            clients = result.scalars().unique().all()

            for client in clients:
                logger.info(f"Processing client: {client.name} (ID: {client.id})")
                
                for profile in client.profiles:
                    stats["total_profiles"] += 1
                    profile_context = f"{client.name}/{profile.name} (ID: {profile.id})"
                    
                    try:
                        # === Pre-flight checks ===
                        if not profile.is_active:
                            logger.info(f"[SKIP] Profile {profile_context} is inactive")
                            stats["profiles_skipped"] += 1
                            continue
                            
                        if target_profile_id and str(profile.id) != target_profile_id:
                            logger.debug(f"[SKIP] Profile {profile_context} not matching target ID")
                            stats["profiles_skipped"] += 1
                            continue

                        if not profile.credentials:
                            logger.warning(f"[SKIP] Profile {profile_context} has no credentials")
                            stats["profiles_skipped"] += 1
                            continue

                        if not profile.credentials.get("is_google_active"):
                            logger.info(f"[SKIP] Profile {profile_context} is not Google-active")
                            stats["profiles_skipped"] += 1
                            continue

                        # === Credential validation (fail fast) ===
                        is_valid, error_msg = validate_google_credentials(profile.credentials)
                        if not is_valid:
                            logger.warning(f"[SKIP] Profile {profile_context} has invalid credentials: {error_msg}")
                            stats["profiles_skipped"] += 1
                            continue

                        # === Authenticate with Google Ads API ===
                        try:
                            customer_id = profile.credentials.get("GOOGLE_ADS_CUSTOMER_ID")
                            async with GoogleAdsClient(profile.credentials, customer_id) as client_ga:
                                authenticated = await client_ga.authenticate()
                                if not authenticated:
                                    logger.error(f"[FAIL] Profile {profile_context} failed Google Ads authentication")
                                    stats["profiles_failed"] += 1
                                    continue
                        except Exception as auth_error:
                            logger.error(f"[FAIL] Profile {profile_context} authentication error: {str(auth_error)}")
                            stats["profiles_failed"] += 1
                            continue

                        account_id = client.id
                        if not account_id:
                            logger.warning(f"[SKIP] Profile {profile_context} has no account ID")
                            stats["profiles_skipped"] += 1
                            continue

                        today = datetime.utcnow().date()

                        # === Initial backfill phase ===
                        if not profile.google_backfill_completed:
                            logger.info(f"[BACKFILL] Starting initial backfill for {profile_context}")
                            logger.info(f"[BACKFILL] google_backfill_completed flag: {profile.google_backfill_completed}")
                            
                            # Determine start date - always go back 2 years for initial backfill
                            # regardless of google_last_synced_at (which may have been set from partial syncs)
                            two_years_ago = today - relativedelta(years=2)
                            
                            if profile.campaign_start_date:
                                start_date = max(profile.campaign_start_date, two_years_ago)
                            else:
                                start_date = two_years_ago
                            
                            # Reset google_last_synced_at to None to ensure we backfill from the beginning
                            profile.google_last_synced_at = None
                            await session.commit()

                            logger.info(f"[BACKFILL] Date range: {start_date} to {today} (2-year historical backfill)")

                            monthly_ranges = generate_calendar_month_ranges(start_date, today)
                            logger.info(f"[BACKFILL] Generated {len(monthly_ranges)} monthly ranges for {profile_context}")
                            backfill_failed = False

                            for month_start, month_end in monthly_ranges:
                                try:
                                    logger.info(f"[BACKFILL] Processing month {month_start} → {month_end} for {profile_context}")
                                    
                                    payload = AnalyticsComputeRequest(
                                        source_type="google_analytics",
                                        metrics=[
                                            "ctr", "cpc", "roas",
                                            "conversion_rate", "cac",
                                            "cpm", "aov"
                                        ],
                                        account_id=str(account_id),
                                        credentials=profile.credentials,
                                        profile_id=str(profile.id),
                                        filters={
                                            "start_date": month_start.isoformat(),
                                            "end_date": month_end.isoformat(),
                                        }
                                    )

                                    await run_analytics(payload)
                                    profile.google_last_synced_at = month_end
                                    await session.commit()
                                    
                                    stats["months_processed"] += 1
                                    logger.info(f"[BACKFILL] ✓ Completed {month_start} → {month_end} for {profile_context}")

                                except Exception as month_error:
                                    stats["months_failed"] += 1
                                    logger.error(f"[BACKFILL] ✗ Failed month {month_start} → {month_end} for {profile_context}: {str(month_error)}")
                                    backfill_failed = True
                                    # Continue to next month instead of aborting entire profile

                            # Only mark backfill complete if all months succeeded
                            if not backfill_failed:
                                await session.execute(
                                    sa_update(Profile)
                                    .where(Profile.id == profile.id)
                                    .values(google_backfill_completed=True)
                                )
                                await session.commit()
                                await session.refresh(profile)
                                logger.info(f"[BACKFILL] ✓ Initial backfill completed for {profile_context}")
                                stats["profiles_succeeded"] += 1
                            else:
                                logger.warning(f"[BACKFILL] ⚠ Partial backfill for {profile_context} (some months failed)")
                                stats["profiles_failed"] += 1
                            
                            continue

                        # === Incremental sync phase ===
                        start_date = (
                            profile.google_last_synced_at + timedelta(days=1)
                            if profile.google_last_synced_at
                            else today
                        )

                        if start_date > today:
                            logger.info(f"[SYNC] Profile {profile_context} is already up-to-date. Skipping incremental sync.")
                            stats["profiles_succeeded"] += 1
                            continue

                        logger.info(f"[SYNC] Starting incremental sync for {profile_context} from {start_date} to {today}")

                        payload = AnalyticsComputeRequest(
                            source_type="google_analytics",
                            metrics=[
                                "ctr", "cpc", "roas",
                                "conversion_rate", "cac",
                                "cpm", "aov"
                            ],
                            account_id=str(account_id),
                            credentials=profile.credentials,
                            profile_id=str(profile.id),
                            filters={
                                "start_date": start_date.isoformat(),
                                "end_date": today.isoformat(),
                            }
                        )

                        await run_analytics(payload)
                        profile.google_last_synced_at = today
                        await session.commit()

                        logger.info(f"[SYNC] ✓ Incremental sync completed for {profile_context} ({start_date} → {today})")
                        stats["profiles_succeeded"] += 1

                    except Exception as profile_error:
                        logger.error(f"[ERROR] Unexpected error processing {profile_context}: {str(profile_error)}", exc_info=True)
                        stats["profiles_failed"] += 1
                        continue

            # === Summary logging ===
            logger.info(
                f"GA historical sync completed. "
                f"Total: {stats['total_profiles']}, "
                f"Succeeded: {stats['profiles_succeeded']}, "
                f"Failed: {stats['profiles_failed']}, "
                f"Skipped: {stats['profiles_skipped']}, "
                f"Months processed: {stats['months_processed']}, "
                f"Months failed: {stats['months_failed']}"
            )

    except Exception as e:
        logger.error(f"Top-level error in GA historical sync: {str(e)}", exc_info=True)
        raise


async def fetch_facebook_analytics_data_history(target_profile_id: str = None):
    """
    Fetch and populate historical Facebook Ads data for all active profiles.
    
    This function performs:
    1. Initial backfill: Fetches data from campaign_start_date (or 2 years ago) to today
    2. Incremental sync: Fetches data from last_synced_at to today
    
    Features:
    - Pre-flight credential validation (fail fast)
    - Per-profile error isolation (one profile's failure doesn't affect others)
    - Month-level error resilience during backfill
    - Comprehensive logging and summary tracking
    
    Args:
        target_profile_id: Optional profile ID to sync only that profile
    """
    
    # Tracking metrics
    stats = {
        "total_profiles": 0,
        "profiles_skipped": 0,
        "profiles_succeeded": 0,
        "profiles_failed": 0,
        "months_processed": 0,
        "months_failed": 0,
    }
    
    try:
        logger.info(f"Starting FA historical data sync at {datetime.utcnow()}")

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Client)
                .where(Client.is_active)
                .options(selectinload(Client.profiles))
            )

            clients = result.scalars().unique().all()

            for client in clients:
                logger.info(f"Processing client: {client.name} (ID: {client.id})")
                
                for profile in client.profiles:
                    stats["total_profiles"] += 1
                    profile_context = f"{client.name}/{profile.name} (ID: {profile.id})"
                    
                    try:
                        # === Pre-flight checks ===
                        if not profile.is_active:
                            logger.info(f"[SKIP] Profile {profile_context} is inactive")
                            stats["profiles_skipped"] += 1
                            continue
                            
                        if target_profile_id and str(profile.id) != target_profile_id:
                            logger.debug(f"[SKIP] Profile {profile_context} not matching target ID")
                            stats["profiles_skipped"] += 1
                            continue

                        if not profile.credentials:
                            logger.warning(f"[SKIP] Profile {profile_context} has no credentials")
                            stats["profiles_skipped"] += 1
                            continue

                        if not profile.credentials.get("is_facebook_active"):
                            logger.info(f"[SKIP] Profile {profile_context} is not Facebook-active")
                            stats["profiles_skipped"] += 1
                            continue

                        # === Credential validation (fail fast) ===
                        is_valid, error_msg = validate_facebook_credentials(profile.credentials)
                        if not is_valid:
                            logger.warning(f"[SKIP] Profile {profile_context} has invalid credentials: {error_msg}")
                            stats["profiles_skipped"] += 1
                            continue

                        # === Authenticate with Facebook Ads API ===
                        try:
                            account_id_fb = profile.credentials.get("FACEBOOK_APP_ID")
                            async with FacebookAdsClient(profile.credentials) as client_fb:
                                authenticated = await client_fb.authenticate()
                                if not authenticated:
                                    logger.error(f"[FAIL] Profile {profile_context} failed Facebook Ads authentication")
                                    stats["profiles_failed"] += 1
                                    continue
                        except Exception as auth_error:
                            logger.error(f"[FAIL] Profile {profile_context} authentication error: {str(auth_error)}")
                            stats["profiles_failed"] += 1
                            continue

                        account_id = client.id
                        if not account_id:
                            logger.warning(f"[SKIP] Profile {profile_context} has no account ID")
                            stats["profiles_skipped"] += 1
                            continue

                        today = datetime.utcnow().date()

                        # === Initial backfill phase ===
                        if not profile.facebook_backfill_completed or profile.facebook_backfill_completed:
                            logger.info(f"[BACKFILL] Starting initial backfill for {profile_context}")
                            
                            # Determine start date - always go back 2 years for initial backfill
                            # regardless of facebook_last_synced_at (which may have been set from partial syncs)
                            two_years_ago = today - relativedelta(years=2)
                            
                            if profile.campaign_start_date:
                                start_date = max(profile.campaign_start_date, two_years_ago)
                            else:
                                start_date = two_years_ago
                            
                            # Reset facebook_last_synced_at to None to ensure we backfill from the beginning
                            profile.facebook_last_synced_at = None
                            await session.commit()

                            logger.info(f"[BACKFILL] Date range: {start_date} to {today} (2-year historical backfill)")

                            monthly_ranges = generate_calendar_month_ranges(start_date, today)
                            backfill_failed = False
                            consecutive_failures = 0
                            max_consecutive_failures = 3

                            for month_idx, (month_start, month_end) in enumerate(monthly_ranges, 1):
                                try:
                                    logger.info(f"[BACKFILL] Processing month {month_start} → {month_end} for {profile_context} ({month_idx}/{len(monthly_ranges)})")
                                    
                                    payload = AnalyticsComputeRequest(
                                        source_type="facebook_ads",
                                        metrics=[
                                            "ctr", "cpc", "roas",
                                            "conversion_rate", "cac",
                                            "cpm", "aov"
                                        ],
                                        account_id=str(account_id),
                                        credentials=profile.credentials,
                                        profile_id=str(profile.id),
                                        filters={
                                            "start_date": month_start.isoformat(),
                                            "end_date": month_end.isoformat(),
                                        }
                                    )

                                    logger.info(f"[BACKFILL] Calling run_analytics for {month_start} → {month_end}")
                                    await run_analytics(payload)
                                    profile.facebook_last_synced_at = month_end
                                    await session.commit()
                                    
                                    stats["months_processed"] += 1
                                    consecutive_failures = 0  # Reset on success
                                    logger.info(f"[BACKFILL] ✓ Completed {month_start} → {month_end} for {profile_context} (months_processed: {stats['months_processed']}/{len(monthly_ranges)})")
                                    
                                    # Add small delay between API calls to avoid rate limiting
                                    await asyncio.sleep(0.5)

                                except Exception as month_error:
                                    stats["months_failed"] += 1
                                    consecutive_failures += 1
                                    logger.error(f"[BACKFILL] ✗ Failed month {month_start} → {month_end} for {profile_context} (attempt {consecutive_failures}/{max_consecutive_failures}): {str(month_error)}", exc_info=True)
                                    backfill_failed = True
                                    
                                    # Break if too many consecutive failures (likely API issue)
                                    if consecutive_failures >= max_consecutive_failures:
                                        logger.error(f"[BACKFILL] ✗ Too many consecutive failures for {profile_context}. Stopping backfill.")
                                        break
                                    # Continue to next month instead of aborting entire profile

                            # Only mark backfill complete if all months succeeded
                            if not backfill_failed and stats["months_processed"] > 0:
                                await session.execute(
                                    sa_update(Profile)
                                    .where(Profile.id == profile.id)
                                    .values(facebook_backfill_completed=True)
                                )
                                await session.commit()
                                await session.refresh(profile)
                                logger.info(f"[BACKFILL] ✓ Initial backfill completed for {profile_context} ({stats['months_processed']} months)")
                                stats["profiles_succeeded"] += 1
                                continue
                            elif backfill_failed:
                                logger.warning(f"[BACKFILL] ⚠ Partial backfill for {profile_context} (some months failed, {stats['months_processed']} months processed)")
                                stats["profiles_failed"] += 1
                                # Don't continue - try incremental sync for remaining data
                            else:
                                logger.warning(f"[BACKFILL] ⚠ No data fetched during backfill for {profile_context}")
                                stats["profiles_failed"] += 1
                                continue

                        # === Incremental sync phase ===
                        start_date = (
                            profile.facebook_last_synced_at + timedelta(days=1)
                            if profile.facebook_last_synced_at
                            else today
                        )

                        if start_date > today:
                            logger.info(f"[SYNC] Profile {profile_context} is already up-to-date. Skipping incremental sync.")
                            stats["profiles_succeeded"] += 1
                            continue

                        logger.info(f"[SYNC] Starting incremental sync for {profile_context} from {start_date} to {today}")

                        payload = AnalyticsComputeRequest(
                            source_type="facebook_ads",
                            metrics=[
                                "ctr", "cpc", "roas",
                                "conversion_rate", "cac",
                                "cpm", "aov"
                            ],
                            account_id=str(account_id),
                            credentials=profile.credentials,
                            profile_id=str(profile.id),
                            filters={
                                "start_date": start_date.isoformat(),
                                "end_date": today.isoformat(),
                            }
                        )

                        await run_analytics(payload)
                        profile.facebook_last_synced_at = today
                        await session.commit()

                        logger.info(f"[SYNC] ✓ Incremental sync completed for {profile_context} ({start_date} → {today})")
                        stats["profiles_succeeded"] += 1

                    except Exception as profile_error:
                        logger.error(f"[ERROR] Unexpected error processing {profile_context}: {str(profile_error)}", exc_info=True)
                        stats["profiles_failed"] += 1
                        continue

            # === Summary logging ===
            logger.info(
                f"FA historical sync completed. "
                f"Total: {stats['total_profiles']}, "
                f"Succeeded: {stats['profiles_succeeded']}, "
                f"Failed: {stats['profiles_failed']}, "
                f"Skipped: {stats['profiles_skipped']}, "
                f"Months processed: {stats['months_processed']}, "
                f"Months failed: {stats['months_failed']}"
            )

    except Exception as e:
        logger.error(f"Top-level error in FA historical sync: {str(e)}", exc_info=True)
        raise

async def fetch_facebook_analytics_data():
    try:
        logger.info("Running FA fetch at:", datetime.utcnow())
        start_date, end_date = get_yesterday_dates()
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Client)
                .where(Client.is_active == True)
                .options(selectinload(Client.profiles))
            )

            clients = result.scalars().unique().all()
            for client in clients:
                for profile in client.profiles:
                    if not profile.is_active:
                        continue

                    if not profile.credentials:
                        continue

                    is_facebook_verified = profile.credentials.get("is_facebook_verified")

                    if not is_facebook_verified:
                        continue

                    account_id = client.id

                    if not account_id:
                        continue

                    payload = AnalyticsComputeRequest(
                        source_type="facebook_ads",
                        metrics=['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov'],
                        account_id=str(account_id),
                        credentials=profile.credentials,
                        profile_id=str(profile.id),
                        filters={
                            "start_date": start_date,
                            "end_date": end_date,
                        }
                    )

                    await run_analytics(payload)

                    logger.info(
                        f"Facebook Analytics client={client.name}, profile={profile.name}"
                    )
        logger.info("Facebook Analytics data fetched successfully")

    except Exception as e:
        logger.error(f"Error in FA cron job: {str(e)}")

def filter_valid_metrics(df, requested_metrics: list[str]) -> list[str]:
    valid_metrics = []
    available_columns = set(df.columns)

    for metric in requested_metrics:
        metric_config = METRIC_REGISTRY.get(metric)

        if not metric_config:
            logger.info(f"Metric '{metric}' not registered. Skipping.")
            continue

        required_columns = set(metric_config["requires"])

        if required_columns.issubset(available_columns):
            valid_metrics.append(metric)
        else:
            missing = required_columns - available_columns
            logger.info(
                f"Skipping metric '{metric}' — missing columns: {missing}"
            )

    return valid_metrics

async def run_analytics(payload: AnalyticsComputeRequest):
    async with AsyncSessionLocal() as session:
        service = AnalyticsService(session)
        request_id = await service.create_analytics_request(payload)
        request = await service.get_request(request_id)
        attempt = 0
        last_exception = None
        while attempt < MAX_RETRIES:
            try:
                attempt += 1
                logger.info(f"Attempt {attempt} started")
                await service.update_status(request, "RUNNING")
                credentials = payload.credentials
                df = await resolve_source(request, credentials)
                df = await asyncio.to_thread(normalize_columns, df)
                df = await asyncio.to_thread(
                    service.apply_filters, df, request.filters
                )
                valid_metrics = filter_valid_metrics(df, request.metrics)
                if valid_metrics:
                    results = await asyncio.to_thread(
                        service.compute_metrics, df, valid_metrics
                    )
                    await service.store_results(request.id, results)

                graphs = await asyncio.to_thread(
                    service.generate_graphs, df, valid_metrics
                )
                summary_metrics = await asyncio.to_thread(
                    MetricsCalculator.calculate_summary_metrics, df
                )

                await service.store_graphs(request.id, graphs)
                await service.store_results(request.id, summary_metrics)

                await service.process_and_store_campaigns(df, request)
                await service.update_status(request, "COMPLETED")
                return

            except Exception as e:
                last_exception = e
                logger.info(f"Attempt {attempt} failed: {str(e)}")

                # Store intermediate failure log
                await service.log_retry_attempt(
                    request.id,
                    attempt,
                    str(e)
                )

                if attempt < MAX_RETRIES:
                    await asyncio.sleep(RETRY_DELAY)  # optional delay before retry
                else:
                    break
        await service.fail_request(request.id, str(last_exception))

async def resolve_source(request, credentials: dict):
    async with AsyncSessionLocal() as session:
        service = AnalyticsService(session)
        if request.source_type == "file":
            blob_url = await service.get_blob_url_from_db(request.source_id)
            source = FileAnalyticsSource(blob_url)
            return await source.load_dataframe()

        if request.source_type == "google_analytics":
            df = await fetch_google_ads_dataframe(
                credentials=credentials,
                start_date=request.filters["start_date"],
                end_date=request.filters["end_date"],
            )
            local_path = await save_df_to_excel_async(df, 'google_analytics')
            blob_url = await asyncio.to_thread( 
                upload_file_to_blob,
                local_file_path=local_path,
                clientId=request.account_id,
            )
            report = await service.upload_facebook_report(
                blob_url=blob_url,
                report_type="google_analytics",
                clientId=request.account_id,
            )
            request.source_id = report.id
            await session.commit()
            return df

        if request.source_type == "facebook_ads":
            df = await fetch_facebook_ads_dataframe(
                credentials=credentials,
                start_date=request.filters["start_date"],
                end_date=request.filters["end_date"],
            )
            local_path = await save_df_to_excel_async(df, 'google_analytics')
            blob_url = await asyncio.to_thread(
                upload_file_to_blob,
                local_file_path=local_path,
                clientId=request.account_id,
            )
            report = await service.upload_facebook_report(
                blob_url=blob_url,
                report_type="facebook_ads",
                clientId=request.account_id,
            )
            request.source_id = report.id
            await session.commit()
            return df

        raise ValueError("Unsupported source type")

async def fetch_facebook_ads_dataframe(
    credentials: dict,
    start_date: str,
    end_date: str,
) -> pd.DataFrame:
    """
    Fetch Facebook Ads insights as a DataFrame.
    
    Args:
        credentials: Facebook Ads credentials
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        
    Returns:
        DataFrame with Facebook Ads insights
    """
    account_id = credentials["FACEBOOK_APP_ID"]
    async with FacebookAdsClient(credentials) as client:
        df = await client.fetch_insights_df(
            account_id=account_id,
            date_from=start_date,
            date_to=end_date,
        )

    # fetch_insights_df already returns a DataFrame, so return it directly
    return df if isinstance(df, pd.DataFrame) else pd.DataFrame()

async def fetch_google_ads_dataframe(
    credentials: dict,
    start_date: str,
    end_date: str,
) -> pd.DataFrame:
    customer_id = credentials["GOOGLE_ADS_CUSTOMER_ID"]
    async with GoogleAdsClient(credentials, customer_id) as client:
        rows = await client.sync(date_from=start_date, date_to=end_date)

    return pd.DataFrame(rows)

async def save_df_to_excel_async(df: pd.DataFrame, source_type: str) -> str:
    temp_dir = f"/tmp/{source_type}"
    os.makedirs(temp_dir, exist_ok=True)

    path = f"{temp_dir}.xlsx"

    await asyncio.to_thread(df.to_excel, path, index=False)

    return path
