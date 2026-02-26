"""Pydantic schemas for analytics data standardization."""

from datetime import date
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class UnifiedMetric(BaseModel):
    """Standardized schema for raw metric data from any integration."""

    source: str = Field(..., description="Source of data (e.g., facebook_ads, google_ads)")
    campaign_id: str | None = None
    campaign_name: str | None = None
    ad_group_id: str | None = None
    ad_group_name: str | None = None
    date: date
    impressions: int = 0
    clicks: int = 0
    cost: float = 0.0
    conversions: float = 0.0
    revenue: float = 0.0
    currency: str = "USD"
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("impressions", "clicks", mode="after")
    @classmethod
    def validate_non_negative_int(cls, v: int) -> int:
        if v < 0:
            raise ValueError("Value must be non-negative")
        return v

    @field_validator("cost", "conversions", "revenue", mode="after")
    @classmethod
    def validate_non_negative_float(cls, v: float) -> float:
        if v < 0.0:
            raise ValueError("Value must be non-negative")
        return v


class DashboardMetrics(BaseModel):
    """High-level metrics for dashboard cards."""

    total_spend: float
    total_revenue: float
    total_conversions: float
    total_clicks: int
    total_impressions: int
    ctr: float
    cpc: float
    cpm: float
    conversion_rate: float
    cpa: float  # Cost Per Acquisition
    roas: float
    aov: float  # Average Order Value
    cac: float  # Customer Acquisition Cost (synonymous with CPA in this context, but kept for clarity)
    previous_period_comparison: dict[str, dict[str, float]] | None = None


class TrendPoint(BaseModel):
    """Single data point for trend charts."""

    date: date
    spend: float
    revenue: float
    conversions: float
    clicks: int
    impressions: int
    roas: float


class TrendData(BaseModel):
    """Response schema for trend charts."""

    interval: Literal["day", "week", "month"]
    data: list[TrendPoint]


class CampaignPerformance(BaseModel):
    """Response schema for campaign table."""

    campaign_id: str
    campaign_name: str
    source: str
    status: str
    spend: float
    revenue: float
    roas: float
    conversions: float
    cpa: float  # Cost per acquisition/conversion
    clicks: int
    ctr: float
    cpc: float


class PlatformPerformance(BaseModel):
    """Response schema for platform-level breakdown."""

    platform: str  # source name
    spend: float
    revenue: float
    conversions: float
    clicks: int
    impressions: int
    roas: float
    cpa: float
    ctr: float
    cpc: float

class AnalyticsFilters(BaseModel):
    start_date: Optional[date] = None
    end_date: Optional[date] = None

class AnalyticsComputeRequest(BaseModel):
    source_type: str  # file | google_analytics | facebook_ads
    metrics: List[str]
    filters: Optional[Dict[str, Any]] = None
    source_id: Optional[int] = None
    account_id: Optional[str] = None
    filters: Optional[AnalyticsFilters] = None
    credentials: dict | None = None
    profile_id: str


class AnalyticsResponse(BaseModel):
    request_id: UUID
    status: str