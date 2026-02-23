import asyncio
import os
import logging
from datetime import datetime, timedelta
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

logger = logging.getLogger(__name__)
settings = get_settings()

IST = pytz.timezone("Asia/Kolkata")

MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds

def get_yesterday_dates():
    now = datetime.now(IST)
    yesterday = now.date() - timedelta(days=1)

    return yesterday.isoformat(), yesterday.isoformat()

async def fetch_google_analytics_data():
    try:
        print("Running GA fetch at:", datetime.utcnow())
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

                    print('sending request')
                    payload = AnalyticsComputeRequest(
                        source_type="google_analytics",
                        metrics=['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov'],
                        account_id=str(account_id),
                        credentials=profile.credentials,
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

async def fetch_facebook_analytics_data():
    try:
        print("Running FA fetch at:", datetime.utcnow())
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

                    print('sending request')
                    payload = AnalyticsComputeRequest(
                        source_type ="facebook_ads",
                        metrics=['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov'],
                        account_id=str(account_id),
                        credentials=profile.credentials,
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
            print(f"Metric '{metric}' not registered. Skipping.")
            continue

        required_columns = set(metric_config["requires"])

        if required_columns.issubset(available_columns):
            valid_metrics.append(metric)
        else:
            missing = required_columns - available_columns
            print(
                f"Skipping metric '{metric}' — missing columns: {missing}"
            )

    return valid_metrics

async def run_analytics(payload: AnalyticsComputeRequest):
    async with AsyncSessionLocal() as session:
        service = AnalyticsService(session)
        request_id = await service.create_analytics_request(payload)
        request = await service.get_request(request_id)
        print(3)
        attempt = 0
        last_exception = None
        while attempt < MAX_RETRIES:
            try:
                attempt += 1
                print(f"Attempt {attempt} started")
                await service.update_status(request, "RUNNING")
                print(4)
                credentials = payload.credentials
                df = await resolve_source(request, credentials)
                print(5)
                df = normalize_columns(df)
                print('after normalize column')
                print(6)
                df = service.apply_filters(df, request.filters)
                valid_metrics = filter_valid_metrics(df, request.metrics)
                if valid_metrics:
                    results = service.compute_metrics(df, valid_metrics)
                    print('results')
                    await service.store_results(request.id, results)
                    print('stored results')
                else:
                    print("No valid metrics to compute. Skipping metric calculation.")
                graphs = service.generate_graphs(df, valid_metrics)
                print('graphs')
                summary_metrics = MetricsCalculator.calculate_summary_metrics(df)
                print('summary_metrics')

                await service.store_graphs(request.id, graphs)
                print('stored graphs')
                await service.store_results(request.id, summary_metrics)
                print('stored summary_metrics')
                print('Campaign Level Data Analytics')
                await service.process_and_store_campaigns(df, request)
                await service.update_status(request, "COMPLETED")
                return

            except Exception as e:
                last_exception = e
                print(f"Attempt {attempt} failed: {str(e)}")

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
        await service.fail_request(request.id, str(e))

async def resolve_source(request, credentials: dict):
    async with AsyncSessionLocal() as session:
        service = AnalyticsService(session)
        print(4)
        print(request.source_type)
        print(request.source_id)
        if request.source_type == "file":
            blob_url = await service.get_blob_url_from_db(request.source_id)
            print(blob_url)
            source = FileAnalyticsSource(blob_url)
            return await source.load_dataframe()

        if request.source_type == "google_analytics":
            print(5)
            print('getting google data')
            df = await fetch_google_ads_dataframe(
                credentials=credentials,
                start_date=request.filters["start_date"],
                end_date=request.filters["end_date"],
            )
            print('got google data')
            local_path = save_df_to_excel(df, 'google_analytics')
            print('upload file to blob')
            blob_url = upload_file_to_blob(
                local_file_path=local_path,
                clientId=request.account_id,
            )
            print('uploaded file to blob')
            report = await service.upload_facebook_report(
                blob_url=blob_url,
                report_type="google_analytics",
                clientId=request.account_id,
            )
            print('uploaded data to db')
            request.source_id = report.id
            await session.commit()
            print('attached id to db')
            return df

        if request.source_type == "facebook_ads":
            print(5)
            print('getting facebook data')
            df = await fetch_facebook_ads_dataframe(
                credentials=credentials,
                start_date=request.filters["start_date"],
                end_date=request.filters["end_date"],
            )
            print('got fb data')
            print(df)
            local_path = save_df_to_excel(df, 'facebook_ads')
            print('upload file to blob')
            blob_url = upload_file_to_blob(
                local_file_path=local_path,
                clientId=request.account_id,
            )
            print('uploaded file to blob')
            report = await service.upload_facebook_report(
                blob_url=blob_url,
                report_type="facebook_ads",
                clientId=request.account_id,
            )
            print('uploaded data to db')
            request.source_id = report.id
            await session.commit()
            print('attached id to db')
            return df

        raise ValueError("Unsupported source type")

async def fetch_facebook_ads_dataframe(
    credentials: dict,
    start_date: str,
    end_date: str,
) -> pd.DataFrame:

    print('sent request to facebook')
    account_id = credentials["FACEBOOK_APP_ID"]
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

    print('sent request to google')
    customer_id = credentials["GOOGLE_ADS_CUSTOMER_ID"]
    async with GoogleAdsClient(credentials, customer_id) as client:
        rows = await client.sync(date_from=start_date, date_to=end_date)

    return pd.DataFrame(rows)

def save_df_to_excel(df: pd.DataFrame, source_type: str) -> str:
    temp_dir = f"/tmp/{source_type}"
    os.makedirs(temp_dir, exist_ok=True)

    path = f"{temp_dir}.xlsx"
    df.to_excel(path, index=False)

    return path
