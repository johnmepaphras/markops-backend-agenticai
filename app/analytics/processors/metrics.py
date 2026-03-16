"""Marketing metrics calculations using Polars for high performance."""

from datetime import date, datetime
from typing import Any

import polars as pl

from app.logging_config import get_logger

logger = get_logger(__name__)


class MetricsCalculator:
    """High-performance metrics calculator using Polars."""

    @staticmethod
    def calculate_ctr(impressions: int | float, clicks: int | float) -> float:
        """
        Calculate Click-Through Rate.
        
        Args:
            impressions: Number of impressions
            clicks: Number of clicks
            
        Returns:
            CTR as percentage
        """
        if impressions == 0:
            return 0.0
        return (clicks / impressions) * 100

    @staticmethod
    def calculate_cpc(cost: float, clicks: int | float) -> float:
        """
        Calculate Cost Per Click.
        
        Args:
            cost: Total cost
            clicks: Number of clicks
        Returns:
            CPC
        """
        if clicks == 0:
            return 0.0
        return cost / clicks

    @staticmethod
    def calculate_roas(conversions_value: float, cost: float) -> float:
        """
        Calculate Return on Ad Spend.
        
        Args:
            conversions_value: Total conversions_value
            cost: Total cost
            
        Returns:
            ROAS ratio
        """
        if cost == 0:
            return 0.0
        return conversions_value / cost

    @staticmethod
    def calculate_conversion_rate(conversions: int | float, clicks: int | float) -> float:
        """
        Calculate Conversion Rate.
        
        Args:
            conversions: Number of conversions
            clicks: Number of clicks
            
        Returns:
            Conversion rate as percentage
        """
        if clicks == 0:
            return 0.0
        return (conversions / clicks) * 100

    @staticmethod
    def calculate_cac(cost: float, conversions: int | float) -> float:
        """
        Calculate Customer Acquisition Cost.
        
        Args:
            cost: Total cost
            conversions: Number of conversions
            
        Returns:
            CAC
        """
        if conversions == 0:
            return 0.0
        return cost / conversions

    @staticmethod
    def calculate_cpm(cost: float, impressions: int | float) -> float:
        """
        Calculate Cost Per Mille (thousand impressions).
        
        Args:
            cost: Total cost
            impressions: Number of impressions
            
        Returns:
            CPM
        """
        if impressions == 0:
            return 0.0
        return (cost / impressions) * 1000

    @staticmethod
    def calculate_aov(conversions_value: float, conversions: int | float) -> float:
        """
        Calculate Average Order Value.
        
        Args:
            conversions_value: Total conversions_value
            conversions: Number of conversions
            
        Returns:
            AOV
        """
        if conversions == 0:
            return 0.0
        return conversions_value / conversions

    @staticmethod
    def process_campaign_metrics(metrics_data: list[dict[str, Any]]) -> pl.DataFrame:
        """
        Process campaign metrics using Polars.
        
        Args:
            metrics_data: List of metric dictionaries
            
        Returns:
            Polars DataFrame with calculated metrics
        """
        # Create DataFrame from data
        df = pl.DataFrame(metrics_data)

        # Calculate derived metrics
        df = df.with_columns([
            # CTR
            pl.when(pl.col("impressions") > 0)
            .then((pl.col("clicks") / pl.col("impressions")) * 100)
            .otherwise(0.0)
            .alias("ctr"),
            # CPC
            pl.when(pl.col("clicks") > 0)
            .then(pl.col("cost") / pl.col("clicks"))
            .otherwise(0.0)
            .alias("cpc"),
            # CPM
            pl.when(pl.col("impressions") > 0)
            .then((pl.col("cost") / pl.col("impressions")) * 1000)
            .otherwise(0.0)
            .alias("cpm"),
            # Conversion Rate
            pl.when(pl.col("clicks") > 0)
            .then((pl.col("conversions") / pl.col("clicks")) * 100)
            .otherwise(0.0)
            .alias("conversion_rate"),
            # CAC
            pl.when(pl.col("conversions") > 0)
            .then(pl.col("cost") / pl.col("conversions"))
            .otherwise(0.0)
            .alias("cac"),
            # ROAS
            pl.when(pl.col("cost") > 0)
            .then(pl.col("conversions_value") / pl.col("cost"))
            .otherwise(0.0)
            .alias("roas"),
        ])

        return df

    @staticmethod
    def aggregate_by_period(
        df: pl.DataFrame, period: str = "day", group_by: list[str] | None = None
    ) -> pl.DataFrame:
        """
        Aggregate metrics by time period.
        
        Args:
            df: Polars DataFrame with metrics
            period: Aggregation period (day, week, month)
            group_by: Additional columns to group by
            
        Returns:
            Aggregated DataFrame
        """
        if group_by is None:
            group_by = []

        # Ensure date column exists
        if "date" not in df.columns:
            raise ValueError("DataFrame must have a 'date' column")

        # Convert date to appropriate period
        if period == "week":
            df = df.with_columns(pl.col("date").dt.truncate("1w").alias("period"))
        elif period == "month":
            df = df.with_columns(pl.col("date").dt.truncate("1mo").alias("period"))
        else:  # day
            df = df.with_columns(pl.col("date").alias("period"))

        # Group and aggregate
        agg_cols = ["period"] + group_by
        
        aggregated = df.group_by(agg_cols).agg([
            pl.col("impressions").sum(),
            pl.col("clicks").sum(),
            pl.col("cost").sum(),
            pl.col("conversions").sum(),
            pl.col("conversions_value").sum(),
        ])

        # Recalculate derived metrics
        aggregated = aggregated.with_columns([
            pl.when(pl.col("impressions") > 0)
            .then((pl.col("clicks") / pl.col("impressions")) * 100)
            .otherwise(0.0)
            .alias("ctr"),
            pl.when(pl.col("clicks") > 0)
            .then(pl.col("cost") / pl.col("clicks"))
            .otherwise(0.0)
            .alias("cpc"),
            pl.when(pl.col("conversions") > 0)
            .then(pl.col("cost") / pl.col("conversions"))
            .otherwise(0.0)
            .alias("cac"),
            pl.when(pl.col("cost") > 0)
            .then(pl.col("conversions_value") / pl.col("cost"))
            .otherwise(0.0)
            .alias("roas"),
        ])

        return aggregated.sort("period")

    @staticmethod
    def compare_periods(
        df: pl.DataFrame, current_start: date, current_end: date, previous_start: date, previous_end: date
    ) -> dict[str, Any]:
        """
        Compare metrics between two time periods.
        
        Args:
            df: Polars DataFrame with metrics
            current_start: Current period start date
            current_end: Current period end date
            previous_start: Previous period start date
            previous_end: Previous period end date
            
        Returns:
            Dictionary with comparison results
        """
        # Filter current period
        current_df = df.filter(
            (pl.col("date") >= current_start) & (pl.col("date") <= current_end)
        )
        
        # Filter previous period
        previous_df = df.filter(
            (pl.col("date") >= previous_start) & (pl.col("date") <= previous_end)
        )

        # Aggregate both periods
        current_agg = current_df.select([
            pl.col("impressions").sum().alias("impressions"),
            pl.col("clicks").sum().alias("clicks"),
            pl.col("cost").sum().alias("cost"),
            pl.col("conversions").sum().alias("conversions"),
            pl.col("conversions_value").sum().alias("conversions_value"),
        ]).to_dicts()[0]

        previous_agg = previous_df.select([
            pl.col("impressions").sum().alias("impressions"),
            pl.col("clicks").sum().alias("clicks"),
            pl.col("cost").sum().alias("cost"),
            pl.col("conversions").sum().alias("conversions"),
            pl.col("conversions_value").sum().alias("conversions_value"),
        ]).to_dicts()[0]

        # Calculate changes
        comparison = {
            "current": current_agg,
            "previous": previous_agg,
            "changes": {},
        }

        for metric in ["impressions", "clicks", "cost", "conversions", "conversions_value"]:
            current_val = current_agg[metric]
            previous_val = previous_agg[metric]
            
            if previous_val > 0:
                change_pct = ((current_val - previous_val) / previous_val) * 100
            else:
                change_pct = 0.0
            
            comparison["changes"][metric] = {
                "absolute": current_val - previous_val,
                "percentage": change_pct,
            }

        return comparison
    
    @staticmethod
    def calculate_summary_metrics(df: pl.DataFrame) -> dict[str, float | int]:
        """
        Calculate high-level dashboard summary metrics.

        Returns:
            Dictionary containing:
            - total_spend
            - total_leads
            - cost_per_click
            - active_campaigns
        """

        if df is None or len(df) == 0:
            return {
                "total_spend": 0.0,
                "total_conversions": 0.0,
                "total_leads": 0,
                "total_clicks": 0,
                "total_reach": 0,
                "cost_per_click": 0.0,
                "cpl": 0.0,
                "active_campaigns": 0,
            }

        # Ensure required columns exist safely
        required_columns = {
            "cost": "cost",
            "clicks": "clicks",
            "conversions": "conversions",
            "campaign_id": "campaign_id",
            "campaign_status": "status",
        }

        if not isinstance(df, pl.DataFrame):
            df = pl.from_pandas(df)

        def safe_sum(col):
            return df.select(pl.col(col).sum()).item() if col in df.columns else 0

        # -------------------------
        # Total Spend
        # -------------------------
        total_spend = safe_sum("cost")

        # -------------------------
        # Total Leads (Assuming conversions = leads)
        # -------------------------
        total_leads = safe_sum("conversions")

        total_impressions = safe_sum("impressions")

        total_reach = safe_sum("reach")

        # -------------------------
        # Total Clicks (for CPC)
        # -------------------------
        total_clicks = safe_sum("clicks")

        # -------------------------
        # Cost Per Click (Aggregated)
        # -------------------------
        cost_per_click = (
            total_spend / total_clicks if total_clicks > 0 else 0.0
        )

        cpl = (
            total_spend / total_leads if total_leads > 0 else 0.0
        )

        # -------------------------
        # Active Campaigns
        # Assumes column "status" == "ACTIVE"
        # -------------------------
        if "campaign_status" in df.columns:
            active_campaigns = (
                df.filter(pl.col("campaign_status") == "ENABLED")
                .select(pl.col("campaign_id").n_unique())
                .item()
            )
        else:
            active_campaigns = 0

        return {
            "total_spend": float(total_spend),
            "total_leads": int(total_leads),
            "total_impressions": int(total_impressions),
            "total_clicks": int(total_clicks),
            "total_reach": int(total_reach),
            "cost_per_click": float(cost_per_click),
            "cpl": float(cpl),
            "active_campaigns": int(active_campaigns),
        }

