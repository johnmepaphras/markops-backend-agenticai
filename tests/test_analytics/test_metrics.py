"""Tests for analytics metrics calculations."""

import pytest
import polars as pl
from datetime import date, timedelta

from app.analytics.processors.metrics import MetricsCalculator


def test_calculate_ctr():
    """Test CTR calculation."""
    calc = MetricsCalculator()
    
    assert calc.calculate_ctr(1000, 50) == 5.0
    assert calc.calculate_ctr(0, 50) == 0.0
    assert calc.calculate_ctr(1000, 0) == 0.0


def test_calculate_cpc():
    """Test CPC calculation."""
    calc = MetricsCalculator()
    
    assert calc.calculate_cpc(100.0, 50) == 2.0
    assert calc.calculate_cpc(100.0, 0) == 0.0


def test_calculate_roas():
    """Test ROAS calculation."""
    calc = MetricsCalculator()
    
    assert calc.calculate_roas(500.0, 100.0) == 5.0
    assert calc.calculate_roas(100.0, 0.0) == 0.0


def test_calculate_conversion_rate():
    """Test conversion rate calculation."""
    calc = MetricsCalculator()
    
    assert calc.calculate_conversion_rate(10, 100) == 10.0
    assert calc.calculate_conversion_rate(10, 0) == 0.0


def test_calculate_cac():
    """Test CAC calculation."""
    calc = MetricsCalculator()
    
    assert calc.calculate_cac(1000.0, 50) == 20.0
    assert calc.calculate_cac(1000.0, 0) == 0.0


def test_calculate_cpm():
    """Test CPM calculation."""
    calc = MetricsCalculator()
    
    assert calc.calculate_cpm(100.0, 10000) == 10.0
    assert calc.calculate_cpm(100.0, 0) == 0.0


def test_process_campaign_metrics():
    """Test processing campaign metrics with Polars."""
    calc = MetricsCalculator()
    
    data = [
        {
            "campaign_id": "1",
            "date": date(2024, 1, 1),
            "impressions": 10000,
            "clicks": 500,
            "cost": 250.0,
            "conversions": 25,
            "revenue": 1000.0,
        },
        {
            "campaign_id": "2",
            "date": date(2024, 1, 2),
            "impressions": 15000,
            "clicks": 600,
            "cost": 300.0,
            "conversions": 30,
            "revenue": 1200.0,
        },
    ]
    
    df = calc.process_campaign_metrics(data)
    
    assert isinstance(df, pl.DataFrame)
    assert "ctr" in df.columns
    assert "cpc" in df.columns
    assert "cpm" in df.columns
    assert "conversion_rate" in df.columns
    assert "cac" in df.columns
    assert "roas" in df.columns
    
    # Check first row calculations
    first_row = df.row(0, named=True)
    assert abs(first_row["ctr"] - 5.0) < 0.01
    assert abs(first_row["cpc"] - 0.5) < 0.01
    assert abs(first_row["roas"] - 4.0) < 0.01


def test_aggregate_by_period():
    """Test period aggregation."""
    calc = MetricsCalculator()
    
    data = [
        {
            "date": date(2024, 1, 1),
            "impressions": 10000,
            "clicks": 500,
            "cost": 250.0,
            "conversions": 25,
            "revenue": 1000.0,
        },
        {
            "date": date(2024, 1, 2),
            "impressions": 15000,
            "clicks": 600,
            "cost": 300.0,
            "conversions": 30,
            "revenue": 1200.0,
        },
    ]
    
    df = pl.DataFrame(data)
    aggregated = calc.aggregate_by_period(df, period="day")
    
    assert isinstance(aggregated, pl.DataFrame)
    assert len(aggregated) == 2
    assert "period" in aggregated.columns


def test_compare_periods():
    """Test period comparison."""
    calc = MetricsCalculator()
    
    today = date.today()
    yesterday = today - timedelta(days=1)
    
    data = [
        {
            "date": yesterday,
            "impressions": 10000,
            "clicks": 500,
            "cost": 250.0,
            "conversions": 25,
            "revenue": 1000.0,
        },
        {
            "date": today,
            "impressions": 15000,
            "clicks": 600,
            "cost": 300.0,
            "conversions": 30,
            "revenue": 1200.0,
        },
    ]
    
    df = pl.DataFrame(data)
    comparison = calc.compare_periods(
        df,
        current_start=today,
        current_end=today,
        previous_start=yesterday,
        previous_end=yesterday,
    )
    
    assert "current" in comparison
    assert "previous" in comparison
    assert "changes" in comparison
    assert comparison["current"]["impressions"] == 15000
    assert comparison["previous"]["impressions"] == 10000
    assert comparison["changes"]["impressions"]["absolute"] == 5000
    assert comparison["changes"]["impressions"]["percentage"] == 50.0
