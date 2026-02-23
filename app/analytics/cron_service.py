import os
import logging
import asyncio
from datetime import datetime, timedelta
import uuid
import pandas as pd
import pytz
from sqlalchemy import UUID

from app.analytics.metric_registry import METRIC_REGISTRY
from app.analytics.processors.metrics import MetricsCalculator
from app.analytics.schemas import AnalyticsComputeRequest
from app.analytics.service import AnalyticsService
from app.config import get_settings
from app.database import AsyncSessionLocal
from app.integrations.facebook_ads.client import FacebookAdsClient
from app.integrations.google_ads.client import GoogleAdsClient
from app.tasks.analytics_source import FileAnalyticsSource
from app.analytics.excel_utils import normalize_columns
from app.utils.blob_storage import upload_file_to_blob

logger = logging.getLogger(__name__)
settings = get_settings()

IST = pytz.timezone("Asia/Kolkata")

def get_yesterday_dates():
    now = datetime.now(IST)
    yesterday = now.date() - timedelta(days=1)
    return yesterday.isoformat(), yesterday.isoformat()

async def fetch_google_analytics_data():
    try:
        logger.info("Running GA fetch")
        start_date, end_date = get_yesterday_dates()
        payload = AnalyticsComputeRequest(
            source_type ="google_analytics",
            metrics = ['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov'],
            account_id = "acdfb25c-e2cf-481c-9cb8-cc54f124afe8",
            filters = {
                "start_date": start_date,
                "end_date": end_date,
            }
        )
        await run_analytics(payload)
        logger.info("Google Analytics data fetched successfully")
    except Exception as e:
        logger.error(f"Error in GA cron job: {str(e)}")

async def fetch_facebook_analytics_data():
    try:
        logger.info("Running FA fetch")
        start_date, end_date = get_yesterday_dates()
        payload = AnalyticsComputeRequest(
            source_type ="facebook_ads",
            metrics = ['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov'],
            account_id = "acdfb25c-e2cf-481c-9cb8-cc54f124afe8",
            filters = {
                "start_date": start_date,
                "end_date": end_date,
            }
        )
        await run_analytics(payload)
        logger.info("Facebook Analytics data fetched successfully")
    except Exception as e:
        logger.error(f"Error in FA cron job: {str(e)}")

async def run_analytics(payload: AnalyticsComputeRequest):
    async with AsyncSessionLocal() as session:
        service = AnalyticsService(session)
        request_id = await service.create_analytics_request(payload)
        request = await service.get_request(request_id)
        
        await service.update_status(request, "RUNNING")
        try:
            df = await resolve_source(request)
            
            # Offload heavy processing
            def _process():
                df_norm = normalize_columns(df)
                df_filtered = service.apply_filters(df_norm, request.filters)
                valid_metrics = AnalyticsService.filter_valid_metrics(df_filtered, request.metrics)
                return df_filtered, valid_metrics
            
            df, valid_metrics = await asyncio.to_thread(_process)

            results = {}
            if valid_metrics:
                results = service.compute_metrics(df, valid_metrics)
            
            # Parallelize graph generation and summary calculation
            graphs_task = service.generate_graphs_async(df, valid_metrics)
            summary_task = asyncio.to_thread(MetricsCalculator.calculate_summary_metrics, df)
            
            graphs, summary_metrics = await asyncio.gather(graphs_task, summary_task)

            # Parallelize storage operations
            storage_tasks = [
                service.store_graphs(request.id, graphs),
                service.store_results(request.id, {**results, **summary_metrics})
            ]
            await asyncio.gather(*storage_tasks)
            
            await service.process_and_store_campaigns(df, request)
            await service.update_status(request, "COMPLETED")

        except Exception as e:
            logger.error(f"Analytics run failed: {str(e)}")
            await service.fail_request(request.id, str(e))

async def resolve_source(request):
    async with AsyncSessionLocal() as session:
        service = AnalyticsService(session)
        if request.source_type == "file":
            blob_url = await service.get_blob_url_from_db(request.source_id)
            source = FileAnalyticsSource(blob_url)
            return await source.load_dataframe()

        if request.source_type == "google_analytics":
            df = await fetch_google_ads_dataframe(
                start_date=request.filters["start_date"],
                end_date=request.filters["end_date"],
            )
            local_path = await asyncio.to_thread(save_df_to_excel_sync, df, 'google_analytics')
            blob_url = await asyncio.to_thread(upload_file_to_blob, local_file_path=local_path, clientId=request.account_id)
            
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
                start_date=request.filters["start_date"],
                end_date=request.filters["end_date"],
            )
            local_path = await asyncio.to_thread(save_df_to_excel_sync, df, 'facebook_ads')
            blob_url = await asyncio.to_thread(upload_file_to_blob, local_file_path=local_path, clientId=request.account_id)
            
            report = await service.upload_facebook_report(
                blob_url=blob_url,
                report_type="facebook_ads",
                clientId=request.account_id,
            )
            request.source_id = report.id
            await session.commit()
            return df

        raise ValueError("Unsupported source type")

async def fetch_facebook_ads_dataframe(start_date: str, end_date: str) -> pd.DataFrame:
    async with FacebookAdsClient() as client:
        rows = await client.fetch_insights_df(
            account_id=settings.facebook_app_id,
            date_from=start_date,
            date_to=end_date,
        )
    return pd.DataFrame(rows)

async def fetch_google_ads_dataframe(start_date: str, end_date: str) -> pd.DataFrame:
    async with GoogleAdsClient() as client:
        rows = await client.sync(date_from=start_date, date_to=end_date)
    return pd.DataFrame(rows)

def save_df_to_excel_sync(df: pd.DataFrame, source_type: str) -> str:
    temp_dir = f"/tmp/{source_type}"
    os.makedirs(temp_dir, exist_ok=True)
    path = f"{temp_dir}.xlsx"
    df.to_excel(path, index=False)
    return path
