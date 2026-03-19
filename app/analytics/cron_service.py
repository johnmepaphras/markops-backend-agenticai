import asyncio
import os
import logging
from datetime import date, datetime, timedelta
import uuid
import pandas as pd
import pytz
from sqlalchemy import UUID, select
from sqlalchemy.orm import selectinload

from app.analytics.metric_registry import METRIC_REGISTRY
from app.analytics.processors.metrics import MetricsCalculator
from app.analytics.schemas import AnalyticsComputeRequest
from app.analytics.service import AnalyticsService
from app.auth.models import Client
from app.config import get_settings
from app.database import AsyncSessionLocal
from sqlalchemy.ext.asyncio import AsyncSession
from app.integrations.facebook_ads.client import FacebookAdsClient
from app.integrations.google_ads.client import GoogleAdsClient
from app.tasks.analytics_source import FileAnalyticsSource
from app.analytics.excel_utils import normalize_columns
from app.utils.blob_storage import upload_file_to_blob
from dateutil.relativedelta import relativedelta

logger = logging.getLogger(__name__)
settings = get_settings()

IST = pytz.timezone("Asia/Kolkata")

MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds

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
                        # metrics=['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov'],
                        metrics=['ctr', 'conversion_rate', 'cpc', 'cpm'],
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

async def fetch_google_analytics_data_history():

    try:
        logger.info(f"Running GA fetch at: {datetime.utcnow()}")

        async with AsyncSessionLocal() as session:

            result = await session.execute(
                select(Client)
                .where(Client.is_active == True)
                .options(selectinload(Client.profiles))
            )

            clients = result.scalars().unique().all()

            for client in clients:
                print(f"processing clint {client}")
                for profile in client.profiles:

                    print(f"processing clint {client}")

                    if not profile.is_active:
                        continue

                    if not profile.credentials:
                        continue

                    if not profile.credentials.get("is_google_active"):
                        continue

                    account_id = client.id
                    if not account_id:
                        continue

                    today = datetime.utcnow().date()

                    if not profile.initial_backfill_completed:
                        start_date = today
                        if profile.last_synced_at:
                            start_date = profile.last_synced_at + timedelta(days=1)

                        else:
                            two_years_ago = today - relativedelta(years=2)

                            if profile.campaign_start_date:
                                start_date = max(profile.campaign_start_date, two_years_ago)
                            else:
                                start_date = two_years_ago

                        monthly_ranges = generate_calendar_month_ranges(
                            start_date,
                            today
                        )

                        for month_start, month_end in monthly_ranges:

                            payload = AnalyticsComputeRequest(
                                source_type="google_analytics",
                                # metrics=[
                                #     'ctr', 'cpc', 'roas',
                                #     'conversion_rate', 'cac',
                                #     'cpm', 'aov'
                                # ],
                                metrics=['ctr', 'conversion_rate', 'cpc', 'cpm'],
                                account_id=str(account_id),
                                credentials=profile.credentials,
                                profile_id=str(profile.id),
                                filters={
                                    "start_date": month_start.isoformat(),
                                    "end_date": month_end.isoformat(),
                                }
                            )

                            await run_analytics(payload)

                            profile.last_synced_at = month_end
                            await session.commit()

                            logger.info(
                                f"Backfilled {month_start} → {month_end} "
                                f"for {client.name}"
                            )

                        profile.initial_backfill_completed = True
                        await session.commit()

                        continue

                    start_date = (
                        profile.last_synced_at + timedelta(days=1)
                        if profile.last_synced_at
                        else today
                    )

                    if start_date > today:
                        continue

                    payload = AnalyticsComputeRequest(
                        source_type="google_analytics",
                        # metrics=[
                        #     'ctr', 'cpc', 'roas',
                        #     'conversion_rate', 'cac',
                        #     'cpm', 'aov'
                        # ],
                        metrics=['ctr', 'conversion_rate', 'cpc', 'cpm'],
                        account_id=str(account_id),
                        credentials=profile.credentials,
                        profile_id=str(profile.id),
                        filters={
                            "start_date": start_date.isoformat(),
                            "end_date": today.isoformat(),
                        }
                    )

                    await run_analytics(payload)

                    profile.last_synced_at = today
                    await session.commit()

                    logger.info(
                        f"Incremental sync {start_date} → {today} "
                        f"for {client.name}"
                    )

        logger.info("-----------------------------------FINISHED-------------------------------------------")
        logger.info("Google Analytics data sync completed")

    except Exception as e:
        logger.error(f"Error in GA cron job: {str(e)}")

async def fetch_facebook_analytics_data_history():

    try:
        logger.info(f"Running FA fetch at: {datetime.utcnow()}")

        async with AsyncSessionLocal() as session:

            result = await session.execute(
                select(Client)
                .where(Client.is_active == True)
                .options(selectinload(Client.profiles))
            )

            clients = result.scalars().unique().all()

            for client in clients:
                print(f'In Client {client}')
                for profile in client.profiles:
                    print(f'In Profile {profile}')

                    if not profile.is_active:
                        continue

                    if not profile.credentials:
                        continue

                    if not profile.credentials.get("is_facebook_active"):
                        continue

                    account_id = client.id
                    if not account_id:
                        print(f'client is {account_id}')
                        continue

                    today = datetime.utcnow().date()
                    print("today= ", today)

                    if not profile.initial_backfill_completed or profile.initial_backfill_completed:
                        print('Profile not backfilled')
                        start_date = today
                        if profile.last_synced_at:
                            start_date = profile.last_synced_at + timedelta(days=1)

                        else:
                            two_years_ago = today - relativedelta(years=2)

                            if profile.campaign_start_date:
                                start_date = max(profile.campaign_start_date, two_years_ago)
                            else:
                                start_date = two_years_ago

                        monthly_ranges = generate_calendar_month_ranges(
                            start_date,
                            today
                        )

                        for month_start, month_end in monthly_ranges:

                            print('month_start= ', month_start)
                            print('month_end= ', month_end)

                            payload = AnalyticsComputeRequest(
                                source_type="facebook_ads",
                                # metrics=[
                                #     'ctr', 'cpc', 'roas',
                                #     'conversion_rate', 'cac',
                                #     'cpm', 'aov'
                                # ],
                                metrics=['ctr', 'conversion_rate', 'cpc', 'cpm'],
                                account_id=str(account_id),
                                credentials=profile.credentials,
                                profile_id=str(profile.id),
                                filters={
                                    "start_date": month_start.isoformat(),
                                    "end_date": month_end.isoformat(),
                                }
                            )

                            print('payload=', payload)

                            await run_analytics(payload)

                            print('run_analytics ended')

                            profile.last_synced_at = month_end
                            await session.commit()

                            logger.info(
                                f"Backfilled {month_start} → {month_end} "
                                f"for {client.name}"
                            )

                        profile.initial_backfill_completed = True
                        await session.commit()

                        continue

                    start_date = (
                        profile.last_synced_at + timedelta(days=1)
                        if profile.last_synced_at
                        else today
                    )

                    if start_date > today:
                        continue

                    payload = AnalyticsComputeRequest(
                        source_type="facebook_ads",
                        # metrics=[
                        #     'ctr', 'cpc', 'roas',
                        #     'conversion_rate', 'cac',
                        #     'cpm', 'aov'
                        # ],
                        metrics=['ctr', 'conversion_rate', 'cpc', 'cpm'],
                        account_id=str(account_id),
                        credentials=profile.credentials,
                        profile_id=str(profile.id),
                        filters={
                            "start_date": start_date.isoformat(),
                            "end_date": today.isoformat(),
                        }
                    )

                    await run_analytics(payload)

                    profile.last_synced_at = today
                    await session.commit()

                    logger.info(
                        f"Incremental sync {start_date} → {today} "
                        f"for {client.name}"
                    )

        logger.info("-----------------------------------FINISHED-------------------------------------------")
        logger.info("Facebook Analytics data sync completed")

    except Exception as e:
        logger.error(f"Error in FA cron job: {str(e)}")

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
                        source_type ="facebook_ads",
                        # metrics=['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov'],
                        metrics=['ctr', 'conversion_rate', 'cpc', 'cpm'],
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
            local_path = await save_df_to_excel_async(df, 'facebook_ads')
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

    account_id = credentials.get("FACEBOOK_AD_ACCOUNT_ID")
    if not account_id:
        # Fallback to FACEBOOK_APP_ID if for some reason it was using that, 
        # but usually it should be the ad account ID
        account_id = credentials.get("FACEBOOK_APP_ID")
        
    async with FacebookAdsClient(credentials) as client:
        rows = await client.fetch_insights_df(
            account_id=account_id,
            date_from=start_date,
            date_to=end_date,
        )

    return pd.DataFrame(rows)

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
