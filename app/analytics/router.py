"""API router for analytics endpoints."""

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.schemas import (
    CampaignPerformance,
    DashboardMetrics,
    PlatformPerformance,
    TrendData,
)
from app.analytics.service import AnalyticsService
from app.auth.permissions import require_role
from app.database import get_db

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
