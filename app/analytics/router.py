"""API router for analytics endpoints."""

import os
from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.models import ReportUpload
from app.analytics.schemas import (
    AnalyticsComputeRequest,
    CampaignPerformance,
    DashboardMetrics,
    PlatformPerformance,
    TrendData,
)
from app.analytics.service import AnalyticsService
from app.auth.permissions import require_role
from app.database import get_db
from app.dependencies import DBSession
from app.tasks.sync_tasks import run_analytics_task

router = APIRouter(prefix="/analytics", tags=["analytics"])


async def get_analytics_service(
    session: Annotated[AsyncSession, Depends(get_db)]
) -> AnalyticsService:
    """Dependency to get AnalyticsService instance."""
    return AnalyticsService(session=session)


@router.get("/dashboard", response_model=DashboardMetrics)
async def get_dashboard_metrics(
    start_date: date | None = None,
    end_date: date | None = None,
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst")),  # require at least analyst role
) -> DashboardMetrics:
    """
    Get aggregated dashboard metrics.
    
    If dates are not provided, defaults to last 30 days.
    """
    if not end_date:
        end_date = date.today()
    if not start_date:
        start_date = end_date - timedelta(days=30)
        
    return await service.get_dashboard_metrics(start_date, end_date)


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


@router.get("/campaigns", response_model=list[CampaignPerformance])
async def get_campaign_performance(
    start_date: date | None = None,
    end_date: date | None = None,
    sort_by: str = Query("spend", description="Metric to sort by"),
    order: str = Query("desc", pattern="^(asc|desc)$", description="Sort order"),
    limit: int | None = Query(None, ge=1, description="Limit number of results"),
    campaign_ids: list[str] | None = Query(None, description="Filter by campaign IDs"),
    sources: list[str] | None = Query(None, description="Filter by sources"),
    service: AnalyticsService = Depends(get_analytics_service),
    _: dict = Depends(require_role("analyst")),
) -> list[CampaignPerformance]:
    """
    Get performance metrics by campaign.
    
    If dates are not provided, defaults to last 30 days.
    """
    if not end_date:
        end_date = date.today()
    if not start_date:
        start_date = end_date - timedelta(days=30)
        
    return await service.get_campaign_performance(
        start_date, end_date, sort_by=sort_by, order=order, limit=limit,
        campaign_ids=campaign_ids, sources=sources
    )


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
    file: UploadFile = File(...),
    service: AnalyticsService = Depends(get_analytics_service),
):
    return await service.upload_excel_report(
        file=file,
    )

@router.get("/reports")
async def list_reports(
    report_type: str | None = Query(None),
    service: AnalyticsService = Depends(get_analytics_service)
):
    return await service.get_reports(report_type)

@router.get("/reports/{report_id}")
async def get_report(
    report_id: int,
    service: AnalyticsService = Depends(get_analytics_service)
):
    return await service.get_report_rows(report_id)

@router.delete("/reports/{report_id}")
async def delete_report(
    report_id: int,
    service: AnalyticsService = Depends(get_analytics_service)
):
    return await service.delete_report(report_id)

@router.post("/compute")
async def compute_analytics(
    payload: AnalyticsComputeRequest,
    service: AnalyticsService = Depends(get_analytics_service),
):
    if (payload.source_type == "file" and not payload.source_id):
        raise ValueError("source_id is required when source_type='file'")
    request_id = await service.create_analytics_request(payload)
    print(request_id)

    # 🔥 Send to Celery
    run_analytics_task.delay(request_id)
    print(1)

    return {
        "analytics_request_id": request_id,
        "status": "PENDING",
    }

@router.get("/data/{request_id}")
async def get_analytics(
    request_id: UUID,
    service: AnalyticsService = Depends(get_analytics_service),
):
    return await service.get_analytics_result(request_id)

