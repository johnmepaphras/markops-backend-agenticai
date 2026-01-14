
import pytest
from datetime import date
from pydantic import ValidationError

from app.analytics.schemas import UnifiedMetric
from app.analytics.cleaning import DataCleaner

def test_unified_metric_validation():
    """Test Pydantic validation for UnifiedMetric."""
    
    # Valid data
    valid_data = {
        "source": "test_source",
        "date": date.today(),
        "impressions": 100,
        "clicks": 10,
        "cost": 50.0,
        "conversions": 2.0,
        "revenue": 100.0
    }
    metric = UnifiedMetric(**valid_data)
    assert metric.impressions == 100
    
    # Invalid negative values
    with pytest.raises(ValidationError):
        UnifiedMetric(
            **{**valid_data, "impressions": -1}
        )
        
    with pytest.raises(ValidationError):
        UnifiedMetric(
            **{**valid_data, "cost": -10.0}
        )

def test_data_cleaner_clean_metrics():
    """Test logical cleaning rules."""
    
    # Use valid base data
    base_data = {
        "source": "test_source",
        "date": date.today(),
        "impressions": 100,
        "clicks": 10,
        "cost": 50.0,
        "conversions": 2.0,
        "revenue": 100.0
    }
    
    # Case 1: More clicks than impressions
    bad_metric = UnifiedMetric(**{**base_data, "clicks": 150, "impressions": 100})
    cleaned = DataCleaner.clean_metrics([bad_metric])
    assert cleaned[0].clicks == 100  # Should be capped at impressions
    
    # Case 2: Outlier detection (logging only, but ensuring no crash)
    # High CPC: Cost 10000, 1 click -> CPC 10000
    outlier_metric = UnifiedMetric(**{**base_data, "cost": 10000.0, "clicks": 1})
    cleaned_outlier = DataCleaner.clean_metrics([outlier_metric])
    assert cleaned_outlier[0].cost == 10000.0  # Currently we only log, not modify
    
def test_data_cleaner_remove_duplicates():
    """Test duplicate removal."""
    
    m1 = UnifiedMetric(
        source="fb", date=date(2023, 1, 1), campaign_id="c1", ad_group_id="a1",
        impressions=100
    )
    m2 = UnifiedMetric(
        source="fb", date=date(2023, 1, 1), campaign_id="c1", ad_group_id="a1",
        impressions=100 # Duplicate of m1
    )
    m3 = UnifiedMetric(
        source="fb", date=date(2023, 1, 1), campaign_id="c1", ad_group_id="a2",
        impressions=100 # Different ad group
    )
    
    metrics = [m1, m2, m3]
    unique = DataCleaner.remove_duplicates(metrics)
    
    assert len(unique) == 2
    assert m1 in unique or m2 in unique
    assert m3 in unique
