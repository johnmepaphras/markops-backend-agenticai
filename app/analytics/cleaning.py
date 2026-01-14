"""Data cleaning and validation utilities for analytics."""

from typing import Any

import polars as pl

from app.analytics.schemas import UnifiedMetric
from app.logging_config import get_logger

logger = get_logger(__name__)


class DataCleaner:
    """Service for cleaning and validating analytics data."""

    @staticmethod
    def clean_metrics(metrics: list[UnifiedMetric]) -> list[UnifiedMetric]:
        """
        Clean and validate a list of metrics.
        
        Args:
            metrics: List of UnifiedMetric objects
            
        Returns:
            List of cleaned UnifiedMetric objects
        """
        if not metrics:
            return []
            
        cleaned_metrics = []
        for metric in metrics:
            # 1. Pydantic validation happens during object creation (already done if passed here)
            # But we can add extra logical checks here that are harder to do in Pydantic models
            
            # Check for logical inconsistencies
            if metric.clicks > metric.impressions and metric.impressions > 0:
                logger.warning(
                    "data_inconsistency_detected",
                    issue="more_clicks_than_impressions",
                    metric_source=metric.source,
                    date=metric.date,
                    clicks=metric.clicks,
                    impressions=metric.impressions
                )
                # Cap clicks at impressions as a simple fix, or flag it
                metric.clicks = metric.impressions
                
            # Check for extreme outliers (simple static thresholds for now)
            # In a real system, this would be dynamic based on historical distributions
            if metric.cost > 0 and metric.clicks > 0:
                cpc = metric.cost / metric.clicks
                if cpc > 500.0: # Arbitrary high threshold for "suspicious" CPC
                     logger.warning(
                        "potential_outlier_detected",
                        metric_type="cpc",
                        value=cpc,
                        source=metric.source
                    )
            
            cleaned_metrics.append(metric)
            
        return cleaned_metrics

    @staticmethod
    def remove_duplicates(metrics: list[UnifiedMetric]) -> list[UnifiedMetric]:
        """
        Remove duplicate metrics if any.
        
        Since we group by (source, date, campaign_id, ad_group_id) in the service,
        duplicates shouldn't technically occur, but this is a safety net.
        """
        seen = set()
        unique_metrics = []
        
        for m in metrics:
            # Create a unique key
            key = (m.source, m.date, m.campaign_id, m.ad_group_id)
            if key not in seen:
                seen.add(key)
                unique_metrics.append(m)
        
        return unique_metrics
