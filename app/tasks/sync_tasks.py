"""Celery tasks for data synchronization."""

import os
import asyncio
from datetime import datetime, timedelta
import uuid
import pandas as pd
from sqlalchemy import UUID

from app.analytics.processors.metrics import MetricsCalculator
from app.analytics.service import AnalyticsService
from app.config import get_settings
from app.database import AsyncSessionLocal
from app.integrations.facebook_ads.client import FacebookAdsClient
from app.integrations.google_ads.client import GoogleAdsClient
from app.integrations.google_sheets.client import GoogleSheetsClient
from app.integrations.semrush.client import SEMrushClient
from app.logging_config import get_logger
from app.tasks.analytics_source import FileAnalyticsSource
from app.tasks.celery_app import celery_app
from app.analytics.excel_utils import normalize_columns
from app.utils.blob_storage import upload_file_to_blob

logger = get_logger(__name__)
settings = get_settings()


@celery_app.task(name="app.tasks.sync_tasks.sync_semrush_data")
def sync_semrush_data(domain: str | None = None) -> dict:
    """
    Sync SEMrush data for a domain.
    
    Args:
        domain: Domain to sync (if None, sync all configured domains)
        
    Returns:
        Sync result
    """
    logger.info("sync_semrush_task_started", domain=domain)
    
    try:
        # TODO: Get domain from configuration or database
        if not domain:
            domain = "example.com"
        
        async def _sync():
            async with SEMrushClient() as client:
                await client.sync(domain=domain)
        
        import asyncio
        asyncio.run(_sync())
        
        logger.info("sync_semrush_task_completed", domain=domain)
        return {"status": "success", "domain": domain}
    except Exception as e:
        logger.error("sync_semrush_task_failed", domain=domain, error=str(e))
        raise


# @celery_app.task(name="app.tasks.sync_tasks.sync_facebook_ads_data")
# def sync_facebook_ads_data(account_id: str | None = None) -> dict:
#     """
#     Sync Facebook Ads data for an account.
    
#     Args:
#         account_id: Facebook Ads account ID
        
#     Returns:
#         Sync result
#     """
#     logger.info("sync_facebook_ads_task_started", account_id=account_id)
    
#     try:
#         # TODO: Get account_id from configuration or database
#         if not account_id:
#             account_id = "123456789"
        
#         # Calculate date range (last 30 days)
#         date_to = datetime.now().strftime("%Y-%m-%d")
#         date_from = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        
#         async def _sync():
#             async with FacebookAdsClient() as client:
#                 await client.sync(
#                     account_id=account_id,
#                     date_from=date_from,
#                     date_to=date_to,
#                 )
        
#         import asyncio
#         asyncio.run(_sync())
        
#         logger.info("sync_facebook_ads_task_completed", account_id=account_id)
#         return {"status": "success", "account_id": account_id}
#     except Exception as e:
#         logger.error("sync_facebook_ads_task_failed", account_id=account_id, error=str(e))
#         raise


# @celery_app.task(name="app.tasks.sync_tasks.sync_google_ads_data")
# def sync_google_ads_data() -> dict:
#     """
#     Sync Google Ads data.
    
#     Returns:
#         Sync result
#     """
#     logger.info("sync_google_ads_task_started")
    
#     try:
#         # Calculate date range (last 30 days)
#         date_to = datetime.now().strftime("%Y-%m-%d")
#         date_from = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        
#         async def _sync():
#             async with GoogleAdsClient() as client:
#                 await client.sync(date_from=date_from, date_to=date_to)
        
#         import asyncio
#         asyncio.run(_sync())
        
#         logger.info("sync_google_ads_task_completed")
#         return {"status": "success"}
#     except Exception as e:
#         logger.error("sync_google_ads_task_failed", error=str(e))
#         raise


@celery_app.task(name="app.tasks.sync_tasks.sync_google_sheets_data")
def sync_google_sheets_data(spreadsheet_id: str, operation: str = "read") -> dict:
    """
    Sync data to/from Google Sheets.
    
    Args:
        spreadsheet_id: Google Sheets spreadsheet ID
        operation: Sync operation (read or write)
        
    Returns:
        Sync result
    """
    logger.info("sync_google_sheets_task_started", spreadsheet_id=spreadsheet_id)
    
    try:
        async def _sync():
            async with GoogleSheetsClient() as client:
                await client.sync(spreadsheet_id=spreadsheet_id, operation=operation)
        
        import asyncio
        asyncio.run(_sync())
        
        logger.info("sync_google_sheets_task_completed", spreadsheet_id=spreadsheet_id)
        return {"status": "success", "spreadsheet_id": spreadsheet_id}
    except Exception as e:
        logger.error(
            "sync_google_sheets_task_failed", spreadsheet_id=spreadsheet_id, error=str(e)
        )
        raise


@celery_app.task(name="app.tasks.sync_tasks.sync_all_integrations")
def sync_all_integrations() -> dict:
    """
    Sync all integrations.
    
    Returns:
        Sync result
    """
    logger.info("sync_all_integrations_task_started")
    
    results = {}
    
    try:
        # Sync SEMrush
        try:
            sync_semrush_data.delay()
            results["semrush"] = "queued"
        except Exception as e:
            logger.error("failed_to_queue_semrush", error=str(e))
            results["semrush"] = "failed"
        
        # Sync Facebook Ads
        try:
            # sync_facebook_ads_data.delay()
            results["facebook_ads"] = "queued"
        except Exception as e:
            logger.error("failed_to_queue_facebook_ads", error=str(e))
            results["facebook_ads"] = "failed"
        
        # Sync Google Ads
        try:
            # sync_google_ads_data.delay()
            results["google_ads"] = "queued"
        except Exception as e:
            logger.error("failed_to_queue_google_ads", error=str(e))
            results["google_ads"] = "failed"
        
        logger.info("sync_all_integrations_task_completed", results=results)
        return {"status": "success", "results": results}
    except Exception as e:
        logger.error("sync_all_integrations_task_failed", error=str(e))
        raise

# @celery_app.task(bind=True, name="app.tasks.sync_tasks.run_analytics_task")
# def run_analytics_task(self, request_id: uuid.UUID):
#     try:
#         logger.info(f"Starting analytics task for request_id={request_id}")
#         asyncio.run(_run_analytics(request_id))
#         logger.info(f"Analytics task completed for request_id={request_id}")

#     except ValueError as e:
#         logger.error(
#             f"Validation error in analytics task {request_id}: {e}",
#             exc_info=True,
#         )
#         raise

# async def _run_analytics(request_id: uuid.UUID):
#     async with AsyncSessionLocal() as session:
#         service = AnalyticsService(session)

#         request = await service.get_request(request_id)
#         print(3)
#         await service.update_status(request, "RUNNING")
#         print(4)
#         try:
#             df = await resolve_source(request)
#             print(5)
#             df = normalize_columns(df)
#             print('after normalize column')
#             print(6)
#             df = service.apply_filters(df, request.filters)
#             results = service.compute_metrics(df, request.metrics)
#             print('results')
#             graphs = service.generate_graphs(df, request.metrics)
#             print('graphs')
#             summary_metrics = MetricsCalculator.calculate_summary_metrics(df)
#             print('summary_metrics')

#             await service.store_results(request.id, results)
#             print('stored results')
#             await service.store_graphs(request.id, graphs)
#             print('stored graphs')
#             await service.store_results(request.id, summary_metrics)
#             print('stored summary_metrics')
#             print('Campaign Level Data Analytics')
#             await service.process_and_store_campaigns(df, request)
#             await service.update_status(request, "COMPLETED")

#         except Exception as e:
#             await service.fail_request(request.id, str(e))

# async def resolve_source(request):
#     async with AsyncSessionLocal() as session:
#         service = AnalyticsService(session)
#         print(4)
#         print(request.source_type)
#         print(request.source_id)
#         if request.source_type == "file":
#             blob_url = await service.get_blob_url_from_db(request.source_id)
#             print(blob_url)
#             source = FileAnalyticsSource(blob_url)
#             return await source.load_dataframe()

#         if request.source_type == "google_analytics":
#             print(5)
#             print('getting google data')
#             df = await fetch_google_ads_dataframe(
#                 start_date=request.filters["start_date"],
#                 end_date=request.filters["end_date"],
#             )
#             print('got google data')
#             local_path = save_df_to_excel(df, 'google_analytics')
#             print('upload file to blob')
#             blob_url = upload_file_to_blob(
#                 local_file_path=local_path,
#                 clientId=request.account_id,
#             )
#             print('uploaded file to blob')
#             report = await service.upload_facebook_report(
#                 blob_url=blob_url,
#                 report_type="google_analytics",
#                 clientId=request.account_id,
#             )
#             print('uploaded data to db')
#             request.source_id = report.id
#             await session.commit()
#             print('attached id to db')
#             return df

#         if request.source_type == "facebook_ads":
#             print(5)
#             print('getting facebook data')
#             df = await fetch_facebook_ads_dataframe(
#                 start_date=request.filters["start_date"],
#                 end_date=request.filters["end_date"],
#             )
#             print('got fb data')
#             print(df)
#             local_path = save_df_to_excel(df, 'facebook_ads')
#             print('upload file to blob')
#             blob_url = upload_file_to_blob(
#                 local_file_path=local_path,
#                 clientId=request.account_id,
#             )
#             print('uploaded file to blob')
#             report = await service.upload_facebook_report(
#                 blob_url=blob_url,
#                 report_type="facebook_ads",
#                 clientId=request.account_id,
#             )
#             print('uploaded data to db')
#             request.source_id = report.id
#             await session.commit()
#             print('attached id to db')
#             return df

#         raise ValueError("Unsupported source type")

# async def fetch_facebook_ads_dataframe(
#     start_date: str,
#     end_date: str,
# ) -> pd.DataFrame:

#     print('sent request to facebook')
#     print(start_date)
#     print(end_date)
#     async with FacebookAdsClient() as client:
#         rows = await client.fetch_insights_df(
#             account_id=settings.facebook_app_id,
#             date_from=start_date,
#             date_to=end_date,
#         )

#     return pd.DataFrame(rows)

# async def fetch_google_ads_dataframe(
#     start_date: str,
#     end_date: str,
# ) -> pd.DataFrame:

#     print('sent request to google')
#     async with GoogleAdsClient() as client:
#         rows = await client.sync(date_from=start_date, date_to=end_date)

#     return pd.DataFrame(rows)

# def save_df_to_excel(df: pd.DataFrame, source_type: str) -> str:
#     temp_dir = f"/tmp/{source_type}"
#     os.makedirs(temp_dir, exist_ok=True)

#     path = f"{temp_dir}.xlsx"
#     df.to_excel(path, index=False)

#     return path