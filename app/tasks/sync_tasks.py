"""Celery tasks for data synchronization."""

from datetime import datetime, timedelta

from app.integrations.facebook_ads.client import FacebookAdsClient
from app.integrations.google_ads.client import GoogleAdsClient
from app.integrations.google_sheets.client import GoogleSheetsClient
from app.integrations.semrush.client import SEMrushClient
from app.logging_config import get_logger
from app.tasks.celery_app import celery_app

logger = get_logger(__name__)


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


@celery_app.task(name="app.tasks.sync_tasks.sync_facebook_ads_data")
def sync_facebook_ads_data(account_id: str | None = None) -> dict:
    """
    Sync Facebook Ads data for an account.
    
    Args:
        account_id: Facebook Ads account ID
        
    Returns:
        Sync result
    """
    logger.info("sync_facebook_ads_task_started", account_id=account_id)
    
    try:
        # TODO: Get account_id from configuration or database
        if not account_id:
            account_id = "123456789"
        
        # Calculate date range (last 30 days)
        date_to = datetime.now().strftime("%Y-%m-%d")
        date_from = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        
        async def _sync():
            async with FacebookAdsClient() as client:
                await client.sync(
                    account_id=account_id,
                    date_from=date_from,
                    date_to=date_to,
                )
        
        import asyncio
        asyncio.run(_sync())
        
        logger.info("sync_facebook_ads_task_completed", account_id=account_id)
        return {"status": "success", "account_id": account_id}
    except Exception as e:
        logger.error("sync_facebook_ads_task_failed", account_id=account_id, error=str(e))
        raise


@celery_app.task(name="app.tasks.sync_tasks.sync_google_ads_data")
def sync_google_ads_data() -> dict:
    """
    Sync Google Ads data.
    
    Returns:
        Sync result
    """
    logger.info("sync_google_ads_task_started")
    
    try:
        # Calculate date range (last 30 days)
        date_to = datetime.now().strftime("%Y-%m-%d")
        date_from = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        
        async def _sync():
            async with GoogleAdsClient() as client:
                await client.sync(date_from=date_from, date_to=date_to)
        
        import asyncio
        asyncio.run(_sync())
        
        logger.info("sync_google_ads_task_completed")
        return {"status": "success"}
    except Exception as e:
        logger.error("sync_google_ads_task_failed", error=str(e))
        raise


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
            sync_facebook_ads_data.delay()
            results["facebook_ads"] = "queued"
        except Exception as e:
            logger.error("failed_to_queue_facebook_ads", error=str(e))
            results["facebook_ads"] = "failed"
        
        # Sync Google Ads
        try:
            sync_google_ads_data.delay()
            results["google_ads"] = "queued"
        except Exception as e:
            logger.error("failed_to_queue_google_ads", error=str(e))
            results["google_ads"] = "failed"
        
        logger.info("sync_all_integrations_task_completed", results=results)
        return {"status": "success", "results": results}
    except Exception as e:
        logger.error("sync_all_integrations_task_failed", error=str(e))
        raise
