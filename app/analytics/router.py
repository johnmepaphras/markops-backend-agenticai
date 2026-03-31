"""API router for analytics endpoints."""

import os
from datetime import date, datetime, timedelta
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, Request
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from app.analytics.cron_service import fetch_live_google_data
from app.limiter import limiter

from app.analytics.models import ReportUpload
from app.analytics.schemas import (
    AnalyticsComputeRequest,
    CampaignPerformance,
    DashboardMetrics,
    PlatformPerformance,
    TrendData,
)
from app.analytics.service import AnalyticsService
from app.auth.permissions import CurrentUser, require_role, CurrentClientId
from app.database import get_db
from app.dependencies import DBSession
from app.cache import analytics_cache
# from app.tasks.sync_tasks import run_analytics_task

router = APIRouter(prefix="/analytics", tags=["analytics"])


async def get_analytics_service(
    session: Annotated[AsyncSession, Depends(get_db)]
) -> AnalyticsService:
    """Dependency to get AnalyticsService instance."""
    return AnalyticsService(session=session)


@router.get("/dashboard", response_model=None)
@limiter.limit("60/minute")
async def get_dashboard_metrics(
    request: Request,
    client_id: CurrentClientId,
    profile_id: str = Query(None),
    source_type: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    """
    Get aggregated dashboard metrics.
    
    If dates are not provided, defaults to last 30 days.
    """
    cache_key = f"{client_id}:{source_type}:{start_date}:{end_date}"

    # Check cache
    if cache_key in analytics_cache:
        print('cached data')
        return analytics_cache[cache_key]
    response = await service.get_dashboard(
        client_id=str(client_id),
        profile_id=str(profile_id),
        source_type=source_type,
        start_date=start_date,
        end_date=end_date,
    )
    analytics_cache[cache_key] = response
    return response


@router.get("/dashboard-profile", response_model=None)
@limiter.limit("60/minute")
async def get_dashboard_metrics_by_profile(
    request: Request,
    client_id: CurrentClientId,
    profile_id: str = Query(None),
    source_type: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    """
    Get aggregated dashboard metrics for profile level.
    
    If dates are not provided, defaults to last 30 days.
    """
    cache_key = f"{client_id}:{profile_id}:{source_type}:{start_date}:{end_date}"

    # Check cache
    if cache_key in analytics_cache:
        print('cached data')
        return analytics_cache[cache_key]
    response = await service.get_dashboard_by_profile(
        client_id=str(client_id),
        profile_id=str(profile_id),
        source_type=source_type,
        start_date=start_date,
        end_date=end_date,
    )
    analytics_cache[cache_key] = response
    return response

@router.get("/dashboard-comparison", response_model=None)
@limiter.limit("60/minute")
async def calculate_dashboard_comparison_metrics(
    request: Request,
    client_id: CurrentClientId,
    profile_id: str = Query(None),
    source_type: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    previous_start_date: Optional[str] = Query(None),
    previous_end_date: Optional[str] = Query(None),
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    """
    Get aggregated dashboard metrics for profile level.
    
    If dates are not provided, defaults to last 30 days.
    """
    cache_key = f"dashboard-comparison{client_id}:{profile_id}:{source_type}:{start_date}:{end_date}:{previous_start_date}:{previous_end_date}"

    # Check cache
    if cache_key in analytics_cache:
        print('cached data')
        return analytics_cache[cache_key]
    response = await service.calculate_dashboard_comparison_metrics(
        client_id=str(client_id),
        profile_id=str(profile_id),
        source_type=source_type,
        start_date=start_date,
        end_date=end_date,
        previous_start_date=previous_start_date,
        previous_end_date=previous_end_date,
    )
    analytics_cache[cache_key] = response
    return response


@router.get("/trend", response_model=TrendData)
async def get_trend_data(
    start_date: date | None = None,
    end_date: date | None = None,
    interval: str = Query("day", pattern="^(day|week|month)$"),
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst")),
) -> TrendData:
    """
    Get trend data for charts.
    
    If dates are not provided, defaults to last 30 days.
    """
    if not end_date:
        end_date = date.today()
    if not start_date:
        start_date = end_date - timedelta(days=30)
        
    return await service.get_trend_data(start_date, end_date, interval)


@router.get("/campaigns", response_model=None)
async def get_campaign_performance(
    # start_date: date | None = None,
    # end_date: date | None = None,
    # sort_by: str = Query("spend", description="Metric to sort by"),
    # order: str = Query("desc", pattern="^(asc|desc)$", description="Sort order"),
    # limit: int | None = Query(None, ge=1, description="Limit number of results"),
    # campaign_ids: list[str] | None = Query(None, description="Filter by campaign IDs"),
    # sources: list[str] | None = Query(None, description="Filter by sources"),
    client_id: CurrentClientId,
    profile_id: str = Query(None),
    source_type: Optional[str] = Query(None),
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
) -> list[CampaignPerformance]:
    """
    Get performance metrics by campaign.
    
    If dates are not provided, defaults to last 30 days.
    """
    # if not end_date:
    #     end_date = date.today()
    # if not start_date:
    #     start_date = end_date - timedelta(days=30)
        
    return await service.get_campaign_list(str(client_id), profile_id, source_type)

@router.get("/filters", response_model=None)
async def get_filters(
    client_id: CurrentClientId,
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    """
    Return Filters List Based On Client
    """
       
    return await service.get_filters(str(client_id))

@router.get("/campaign/{campaign_id}/{start_date}/{end_date}", response_model=None)
@limiter.limit("10/minute")
async def get_campaign(
    request: Request,
    client_id: CurrentClientId,
    campaign_id: str,
    start_date: str,
    end_date: str,
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    """
    Return Campaign Based On ID
    """
    start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
    end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()
    if start_dt == end_dt:
       print('same day')
       return await service.get_campaign(str(client_id), campaign_id, start_date, end_date)
    else:
        print('more than one day')
        cache_key = f"{client_id}:{campaign_id}:{start_date}:{end_date}"

        # Check cache
        # if cache_key in analytics_cache:
            # print('cached data')
            # return analytics_cache[cache_key]
        response = await service.calculate_data_more_than_one_day(str(client_id), campaign_id, start_dt, end_dt)
        # analytics_cache[cache_key] = response
        return response

@router.get("/campaign-comparison/{campaign_id}/{start_date}/{end_date}/{previous_start_date}/{previous_end_date}", response_model=None)
@limiter.limit("10/minute")
async def get_campaign(
    request: Request,
    client_id: CurrentClientId,
    campaign_id: str,
    start_date: str,
    end_date: str,
    previous_start_date: str,
    previous_end_date: str,
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    """
    Return Campaign Based On ID
    """
    cache_key = f"{client_id}:{campaign_id}:{start_date}:{end_date}:{previous_start_date}:{previous_end_date}"
    start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
    end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()

    # Check cache
    if cache_key in analytics_cache:
        print('cached data')
        return analytics_cache[cache_key]
    response = await service.calculate_campaign_comparison_metrics(str(client_id), campaign_id, start_dt, end_dt, previous_start_date, previous_end_date)
    analytics_cache[cache_key] = response
    return response

@router.get("/platforms", response_model=list[PlatformPerformance])
async def get_platform_performance(
    start_date: date | None = None,
    end_date: date | None = None,
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst")),
) -> list[PlatformPerformance]:
    """
    Get aggregated performance metrics by platform.
    
    If dates are not provided, defaults to last 30 days.
    """
    if not end_date:
        end_date = date.today()
    if not start_date:
        start_date = end_date - timedelta(days=30)
        
    return await service.get_platform_performance(start_date, end_date)

# UPLOAD_DIR = "app/uploads"
# os.makedirs(UPLOAD_DIR, exist_ok=True)

# @router.post("/upload")
# async def upload_report(
#     file: UploadFile = File(...),
#     service: AnalyticsService = Depends(get_analytics_service)
# ):
#     return await service.ingest_excel_report(
#         file=file,
#         upload_path=UPLOAD_DIR,
#     )

@router.post("/upload")
async def upload_report(
    client_id: CurrentClientId,
    file: UploadFile = File(...),
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "superadmin")),
):
    return await service.upload_excel_report(
        file=file,
        clientId=str(client_id)
    )

@router.get("/reports")
async def list_reports(
    client_id: CurrentClientId,
    report_type: str | None = Query(None),
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    return await service.get_reports(report_type)

@router.get("/reports/{report_id}")
async def get_report(
    report_id: int,
    client_id: CurrentClientId,
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    return await service.get_report_rows(report_id)

@router.delete("/reports/{report_id}")
async def delete_report(
    report_id: int,
    client_id: CurrentClientId,
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "superadmin")),
):
    return await service.delete_report(report_id)

@router.post("/compute")
async def compute_analytics(
    payload: AnalyticsComputeRequest,
    client_id: CurrentClientId,
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "superadmin")),
):
    if (payload.source_type == "file" and not payload.source_id):
        raise ValueError("source_id is required when source_type='file'")
    payload.account_id = str(client_id)
    request_id = await service.create_analytics_request(payload)

    # run_analytics_task.delay(request_id)
    print(1)

    return {
        "analytics_request_id": request_id,
        "status": "PENDING",
    }

@router.get("/data/{request_id}")
async def get_analytics(
    request_id: UUID,
    client_id: CurrentClientId,
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    return await service.get_analytics_result(request_id)

@router.get("/request-live-google-data")
async def get_analytics(
    client_id: CurrentClientId,
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst", "clientadmin", "admin", "user", "viewer", "superadmin")),
):
    return await fetch_live_google_data(client_id)

