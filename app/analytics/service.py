"""Service for analytics data aggregation and processing."""

import json
import asyncio
import os
from datetime import date, datetime, timedelta
from typing import Any, List, Optional
import uuid
import warnings

from fastapi import HTTPException, UploadFile
import numpy as np
import pandas as pd
import polars as pl
from sqlalchemy import Date, cast, delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from uuid import UUID

from app.ai.schemas import CampaignReport
from app.analytics.metric_registry import METRIC_REGISTRY
from app.analytics.models import AIReport, AnalyticsGraph, AnalyticsRequest, AnalyticsResult, AnalyticsRetryLog, CampaignAnalytics, ReportUpload
from app.analytics.processors.metrics import MetricsCalculator
from app.analytics.schemas import (
    CampaignPerformance,
    DashboardMetrics,
    PlatformPerformance,
    TrendData,
    TrendPoint,
    UnifiedMetric,
)
from app.analytics.validators import CAMPAIGN_REPORT_COLUMNS
from app.integrations.facebook_ads.client import FacebookAdsClient
from app.integrations.google_ads.client import GoogleAdsClient
from app.integrations.semrush.client import SEMrushClient
from app.logging_config import get_logger
from app.utils.blob_storage import upload_file_to_blob

logger = get_logger(__name__)

def json_safe(data):
    return json.loads(json.dumps(data, default=str))

class AnalyticsService:
    """Service for coordinating analytics data fetching and processing."""

    def __init__(
        self,
        session: AsyncSession,
        # facebook_client: FacebookAdsClient | None = None,
        # google_ads_client: GoogleAdsClient | None = None,
        semrush_client: SEMrushClient | None = None,
    ):
        self.session = session
        # self.facebook_client = facebook_client or FacebookAdsClient()
        # self.google_ads_client = google_ads_client or GoogleAdsClient()
        self.semrush_client = semrush_client or SEMrushClient()
        self.calculator = MetricsCalculator()

    async def get_dashboard_metrics(
        self, start_date: date, end_date: date
    ) -> DashboardMetrics:
        """
        Get aggregated metrics for the dashboard.
        
        Args:
            start_date: Start date for metrics
            end_date: End date for metrics
            
        Returns:
            DashboardMetrics object
        """
        # Fetch data from all sources (mocked for now as we don't have live API keys)
        # In a real scenario, we would call:
        # fb_data = await self.facebook_client.get_insights(...)
        # google_data = await self.google_ads_client.get_performance(...)
        
        # For now, we'll fetch from our local database where sync tasks have stored data
        # But since we haven't implemented the sync storage yet, let's use a placeholder 
        # that would normally query the MarketingMetric model
        
        # TODO: Replace with actual database query once sync is fully connected
        raw_metrics = await self._fetch_metrics_from_db(start_date, end_date)
        
        if not raw_metrics:
            return DashboardMetrics(
                total_spend=0.0,
                total_revenue=0.0,
                total_conversions=0.0,
                total_clicks=0,
                total_impressions=0,
                ctr=0.0,
                cpc=0.0,
                cpm=0.0,
                conversion_rate=0.0,
                cpa=0.0,
                roas=0.0,
                aov=0.0,
                cac=0.0,
            )

        # Convert to Polars DataFrame for processing
        df = pl.DataFrame([m.model_dump() for m in raw_metrics])
        
        # Aggregate totals
        totals = df.select([
            pl.col("cost").sum().alias("spend"),
            pl.col("revenue").sum(),
            pl.col("conversions").sum(),
            pl.col("clicks").sum(),
            pl.col("impressions").sum(),
        ]).to_dicts()[0]
        
        # Calculate derived metrics
        ctr = self.calculator.calculate_ctr(totals["impressions"], totals["clicks"])
        cpc = self.calculator.calculate_cpc(totals["spend"], totals["clicks"])
        cpm = self.calculator.calculate_cpm(totals["spend"], totals["impressions"])
        conversion_rate = self.calculator.calculate_conversion_rate(totals["conversions"], totals["clicks"])
        
        roas = self.calculator.calculate_roas(totals["revenue"], totals["spend"])
        cac = self.calculator.calculate_cac(totals["spend"], totals["conversions"])
        cpa = cac  # In this context we treat them as same
        aov = self.calculator.calculate_aov(totals["revenue"], totals["conversions"])
        
        # Calculate comparison with previous period
        # Previous period is the same duration immediately preceding the current period
        duration = end_date - start_date
        previous_end = start_date - timedelta(days=1)
        previous_start = previous_end - duration
        
        # Filter data for previous period from the wider fetched range
        # Note: We need to ensure we fetched enough data.
        # Ideally, we should have fetched [previous_start, end_date] initially.
        # Let's refactor to fetch the needed range now.
        
        # We need to re-fetch to ensure we have the previous period data
        # Optimize: In a real app we'd fetch once with the wider range
        raw_metrics_prev = await self._fetch_metrics_from_db(previous_start, previous_end)
        
        comparison = None
        if raw_metrics_prev:
             df_prev = pl.DataFrame([m.model_dump() for m in raw_metrics_prev])
             
             # Calculate previous aggregation
             prev_totals = df_prev.select([
                pl.col("cost").sum().alias("spend"),
                pl.col("revenue").sum(),
                pl.col("conversions").sum(),
                pl.col("clicks").sum(),
                pl.col("impressions").sum(),
             ]).to_dicts()[0]
             
             comparison = {}
             # Compare correct fields
             metrics_map = {
                 "spend": "spend",
                 "revenue": "revenue",
                 "conversions": "conversions",
                 "clicks": "clicks",
                 "impressions": "impressions"
             }
             
             for metric_name, key in metrics_map.items():
                 curr_val = totals[key]
                 prev_val = prev_totals[key]
                 
                 change = curr_val - prev_val
                 pct = (change / prev_val * 100) if prev_val != 0 else 0.0
                 
                 comparison[metric_name] = {
                     "value": prev_val,
                     "change": change,
                     "percentage": pct
                 }

        return DashboardMetrics(
            total_spend=totals["spend"],
            total_revenue=totals["revenue"],
            total_conversions=totals["conversions"],
            total_clicks=totals["clicks"],
            total_impressions=totals["impressions"],
            ctr=ctr,
            cpc=cpc,
            cpm=cpm,
            conversion_rate=conversion_rate,
            cpa=cpa,
            roas=roas,
            aov=aov,
            cac=cac,
            previous_period_comparison=comparison
        )

    async def get_trend_data(
        self, start_date: date, end_date: date, interval: str = "day"
    ) -> TrendData:
        """
        Get time-series trend data.
        
        Args:
            start_date: Start date
            end_date: End date
            interval: Aggregation interval (day, week, month)
            
        Returns:
            TrendData object
        """
        raw_metrics = await self._fetch_metrics_from_db(start_date, end_date)
        
        if not raw_metrics:
            return TrendData(interval=interval, data=[])
            
        df = pl.DataFrame([m.model_dump() for m in raw_metrics])
        
        # Aggregate by period
        if interval == "week":
            df = df.with_columns(pl.col("date").dt.truncate("1w").alias("period"))
            upsample_interval = "1w"
        elif interval == "month":
            df = df.with_columns(pl.col("date").dt.truncate("1mo").alias("period"))
            upsample_interval = "1mo"
        else:
            df = df.with_columns(pl.col("date").alias("period"))
            upsample_interval = "1d"
            
        aggregated = df.group_by("period").agg([
            pl.col("cost").sum().alias("spend"),
            pl.col("revenue").sum(),
            pl.col("conversions").sum(),
            pl.col("clicks").sum(),
            pl.col("impressions").sum(),
        ]).sort("period")
        
        # Fill gaps with zero values using upsampling
        # We need to cast 'period' to datetime/date properly for upsample if needed, 
        # but Polars upsample works on sorted dataframes with a temporal column.
        aggregated = (
            aggregated.upsample(time_column="period", every=upsample_interval)
            .with_columns([
                pl.col("spend").fill_null(0.0),
                pl.col("revenue").fill_null(0.0),
                pl.col("conversions").fill_null(0.0),
                pl.col("clicks").fill_null(0),
                pl.col("impressions").fill_null(0),
            ])
        )
        
        points = []
        for row in aggregated.to_dicts():
            roas = self.calculator.calculate_roas(row["revenue"], row["spend"])
            points.append(TrendPoint(
                date=row["period"],
                spend=row["spend"],
                revenue=row["revenue"],
                conversions=row["conversions"],
                clicks=row["clicks"],
                impressions=row["impressions"],
                roas=roas
            ))
            
        return TrendData(interval=interval, data=points)

        return results

    async def get_platform_performance(
        self, start_date: date, end_date: date
    ) -> list[PlatformPerformance]:
        """
        Get aggregated performance metrics by platform.
        
        Args:
            start_date: Start date
            end_date: End date
            
        Returns:
            List of PlatformPerformance objects
        """
        raw_metrics = await self._fetch_metrics_from_db(start_date, end_date)
        
        if not raw_metrics:
            return []
            
        df = pl.DataFrame([m.model_dump() for m in raw_metrics])
        
        # Group by platform (source)
        platforms = df.group_by("source").agg([
            pl.col("cost").sum().alias("spend"),
            pl.col("revenue").sum(),
            pl.col("conversions").sum(),
            pl.col("clicks").sum(),
            pl.col("impressions").sum(),
        ])
        
        results = []
        for row in platforms.to_dicts():
            ctr = self.calculator.calculate_ctr(row["impressions"], row["clicks"])
            cpc = self.calculator.calculate_cpc(row["spend"], row["clicks"])
            roas = self.calculator.calculate_roas(row["revenue"], row["spend"])
            cpa = self.calculator.calculate_cac(row["spend"], row["conversions"])
            
            results.append(PlatformPerformance(
                platform=row["source"],
                spend=row["spend"],
                revenue=row["revenue"],
                conversions=row["conversions"],
                clicks=row["clicks"],
                impressions=row["impressions"],
                roas=roas,
                cpa=cpa,
                ctr=ctr,
                cpc=cpc
            ))
            
        return results

    async def get_campaign_performance(
        self, 
        start_date: date, 
        end_date: date,
        sort_by: str = "spend",
        order: str = "desc",
        limit: int | None = None,
        campaign_ids: list[str] | None = None,
        sources: list[str] | None = None
    ) -> list[CampaignPerformance]:
        """
        Get performance metrics by campaign.
        
        Args:
            start_date: Start date
            end_date: End date
            sort_by: Metric to sort by (spend, revenue, roas, etc.)
            order: Sort order (asc/desc)
            limit: Number of campaigns to return
            campaign_ids: Filter by specific campaign IDs
            sources: Filter by specific sources
            
        Returns:
            List of CampaignPerformance objects
        """
        raw_metrics = await self._fetch_metrics_from_db(start_date, end_date)
        
        if not raw_metrics:
            return []
            
        df = pl.DataFrame([m.model_dump() for m in raw_metrics])
        
        # Apply filters
        if campaign_ids:
            df = df.filter(pl.col("campaign_id").is_in(campaign_ids))
            
        if sources:
            df = df.filter(pl.col("source").is_in(sources))
        
        if df.is_empty():
            return []
        
        # Group by campaign
        campaigns = df.group_by(["campaign_id", "campaign_name", "source"]).agg([
            pl.col("cost").sum(),  # Keep as 'cost' for calculator
            pl.col("revenue").sum(),
            pl.col("conversions").sum(),
            pl.col("clicks").sum(),
            pl.col("impressions").sum(),
        ])
        
        # Calculate derived metrics for sorting
        df_results = self.calculator.process_campaign_metrics(campaigns.to_dicts())
        
        # Rename cost to spend for consistent output if needed, or mapped below
        df_results = df_results.rename({"cost": "spend"})
        
        # Sort
        descending = True if order.lower() == "desc" else False
        if sort_by in df_results.columns:
            df_results = df_results.sort(sort_by, descending=descending)
            
        # Limit
        if limit:
            df_results = df_results.head(limit)
            
        results = []
        for row in df_results.to_dicts():
            results.append(CampaignPerformance(
                campaign_id=row["campaign_id"] or "unknown",
                campaign_name=row["campaign_name"] or "Unknown Campaign",
                source=row["source"],
                status="active",  # TODO: Fetch actual status
                spend=row["spend"],
                revenue=row["revenue"],
                roas=row["roas"],
                conversions=row["conversions"],
                cpa=row["cac"],  # cac is alias for cpa here
                clicks=row["clicks"],
                ctr=row["ctr"],
                cpc=row["cpc"]
            ))
            
        return results

    async def _fetch_metrics_from_db(
        self, start_date: date, end_date: date
    ) -> list[UnifiedMetric]:
        """
        Fetch metrics from database and reshape into UnifiedMetric objects.
        
        The MarketingMetric table stores metrics in long format (one row per metric type).
        We need to pivot this to wide format (one row per entity with columns for each metric).
        """
        from sqlalchemy import select
        from app.analytics.models import MarketingMetric

        # Query metrics within date range
        query = select(MarketingMetric).where(
            MarketingMetric.date >= start_date,
            MarketingMetric.date <= end_date
        )
        result = await self.session.execute(query)
        metrics = result.scalars().all()
        
        if not metrics:
            return []
            
        # Group by unique entity (source + date + campaign/ad_group)
        # We use a composite key for grouping
        grouped_data: dict[str, dict[str, Any]] = {}
        
        for m in metrics:
            # Create a unique key for grouping
            # Dimensions usually contain campaign_id, ad_group_id etc.
            campaign_id = m.dimensions.get("campaign_id")
            ad_group_id = m.dimensions.get("ad_group_id")
            
            key = f"{m.source}_{m.date}_{campaign_id}_{ad_group_id}"
            
            if key not in grouped_data:
                grouped_data[key] = {
                    "source": m.source,
                    "date": m.date,
                    "campaign_id": campaign_id,
                    "campaign_name": m.dimensions.get("campaign_name"),
                    "ad_group_id": ad_group_id,
                    "ad_group_name": m.dimensions.get("ad_group_name"),
                    "metadata": m.dimensions,
                    # Initialize metrics
                    "impressions": 0,
                    "clicks": 0,
                    "cost": 0.0,
                    "conversions": 0.0,
                    "revenue": 0.0,
                }
            
            # Map metric types to schema fields
            if m.metric_type == "impressions":
                grouped_data[key]["impressions"] += int(m.value)
            elif m.metric_type == "clicks":
                grouped_data[key]["clicks"] += int(m.value)
            elif m.metric_type in ["cost", "spend"]:
                grouped_data[key]["cost"] += float(m.value)
            elif m.metric_type == "conversions":
                grouped_data[key]["conversions"] += float(m.value)
            elif m.metric_type == "revenue":
                grouped_data[key]["revenue"] += float(m.value)
                
        # Convert to UnifiedMetric objects
        unified_metrics = [UnifiedMetric(**data) for data in grouped_data.values()]
        
        # Apply cleaning
        from app.analytics.cleaning import DataCleaner
        cleaned_metrics = DataCleaner.clean_metrics(unified_metrics)
        cleaned_metrics = DataCleaner.remove_duplicates(cleaned_metrics)
        
        return cleaned_metrics

    #file
    #store file data directly in db
    # async def ingest_excel_report(
    #         self,
    #         file: UploadFile,
    #         upload_path: str,
    #     ) -> dict:

    #         if not file.filename.endswith((".xls", ".xlsx")):
    #             raise HTTPException(status_code=400, detail="Invalid file type")
            
    #         warnings.filterwarnings(
    #             "ignore",
    #             message="Workbook contains no default style*",
    #         )

    #         file_path = f"{upload_path}/{file.filename}"
    #         contents = await file.read()
    #         with open(file_path, "wb") as f:
    #             f.write(contents)

    #         df = pd.read_excel(file_path)

    #         # report_type = AnalyticsService._detect_report_type(df)

    #         # if report_type == "campaign_report":
    #         AnalyticsService._validate_campaign_report(df)

    #         records = AnalyticsService._prepare_rows(
    #             df=df,
    #             report_type="campaign_report",
    #             filename=file.filename,
    #         )

    #         await self.session.execute(insert(ReportUpload), records)
    #         await self.session.commit()

    #         return {
    #             "report_type": "campaign_report",
    #             "rows_ingested": len(records),
    #         }

    #store file in blob storage and store meta data in db
    async def upload_excel_report(
            self,
            file: UploadFile,
            clientId: str,
        ) -> dict:

            if not file.filename.endswith((".xls", ".xlsx")):
                raise HTTPException(status_code=400, detail="Invalid file type")
            
            warnings.filterwarnings(
                "ignore",
                message="Workbook contains no default style*",
            )

            temp_dir = "/tmp/uploads"
            os.makedirs(temp_dir, exist_ok=True)

            local_file_path = os.path.join(temp_dir, file.filename)

            contents = await file.read()
            with open(local_file_path, "wb") as f:
                f.write(contents)

            df = pd.read_excel(local_file_path)

            AnalyticsService._validate_campaign_report(df)

            blob_url = upload_file_to_blob(
                local_file_path=local_file_path,
                clientId=clientId,
            )

            record = {
                "report_type": "campaign_report",
                "filename": file.filename,
                "row_data": {
                    "filename": file.filename,
                    "blob_url": blob_url,
                    "campaign_type": "campaign_report",
                    "client_id": clientId,
                    "size": file.size,
                },
            }

            await self.session.execute(
                insert(ReportUpload).values(record)
            )
            await self.session.commit()

            return {
                "report_type": "campaign_report",
                "blob_url": blob_url,
            }

    async def upload_facebook_report(
            self,
            blob_url: str,
            report_type: str,
            clientId: str,
        ) -> dict:

            record = {
                "report_type": report_type,
                "filename": report_type,
                "row_data": {
                    "filename": report_type,
                    "blob_url": blob_url,
                    "campaign_type": report_type,
                    "client_id": clientId,
                },
            }

            report = ReportUpload(**record)

            self.session.add(report)
            await self.session.commit()
            await self.session.refresh(report)

            return report

    async def get_reports(self, report_type: str | None = None):
        stmt = select(ReportUpload)

        if report_type:
            stmt = stmt.where(ReportUpload.report_type == report_type)

        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_report_rows(self, report_id: int):
        stmt = select(ReportUpload).where(ReportUpload.id == report_id)
        result = await self.session.execute(stmt)
        report = result.scalar_one_or_none()

        if not report:
            raise HTTPException(status_code=404, detail="Report not found")

        return report

    async def delete_report(self, report_id: int):
        stmt = select(ReportUpload).where(ReportUpload.id == report_id)
        result = await self.session.execute(stmt)
        report = result.scalar_one_or_none()

        if not report:
            raise HTTPException(status_code=404, detail="Report not found")

        file_path = os.path.join("app/uploads", report.filename)
        if os.path.exists(file_path):
            os.remove(file_path)

        await self.session.execute(
            delete(ReportUpload).where(ReportUpload.id == report_id)
        )
        await self.session.commit()

        return {"message": "Report and file deleted successfully"}
    
    # @staticmethod
    # def _detect_report_type(df: pd.DataFrame) -> str:
    #     if CAMPAIGN_REPORT_COLUMNS.issubset(set(df.columns)):
    #         return "campaign_report"

    #     raise HTTPException(
    #         status_code=400,
    #         detail="Unsupported report format",
    #     )

    @staticmethod
    def _validate_campaign_report(df: pd.DataFrame) -> None:
        missing = CAMPAIGN_REPORT_COLUMNS - set(df.columns)
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Missing columns: {missing}",
            )

    @staticmethod
    def _prepare_rows(df, report_type, filename):
        df = df.fillna("")
        return [
            {
                "report_type": report_type,
                "filename": filename,
                "row_data": row,
            }
            for row in df.to_dict(orient="records")
        ]
    
    async def create_analytics_request(self, payload):
        #storing client_id as account_id
        request = AnalyticsRequest(
            id=uuid.uuid4(),
            source_type=payload.source_type,
            source_id=payload.source_id,
            account_id=payload.account_id,
            profile_id=payload.profile_id,
            metrics=payload.metrics,
            filters = payload.filters.model_dump(mode="json") if payload.filters else None,
            status="PENDING",
        )

        self.session.add(request)
        await self.session.commit()

        return request.id


    async def get_analytics_result(self, request_id: UUID):
        request = await self.session.get(AnalyticsRequest, request_id)

        if not request:
            return {
                "status": "NOT_FOUND",
                "source": "",
                "filters": {},
                "metrics": [],
                "graphs": [],
            }

        metrics_result = await self.session.execute(
            select(AnalyticsResult)
            .where(AnalyticsResult.analytics_request_id == request_id)
        )

        metrics = [
            {
                "name": r.metric_name,
                "value": r.metric_value,
            }
            for r in metrics_result.scalars().all()
        ] if metrics_result else []

        graphs_result = await self.session.execute(
            select(AnalyticsGraph)
            .where(AnalyticsGraph.analytics_request_id == request_id)
        )

        graphs = [
            {
                "type": g.graph_type,
                "metric": g.metric_name,
                "data": g.graph_data,
            }
            for g in graphs_result.scalars().all()
        ] if graphs_result else []

        filters_data = getattr(request, "filters", {}) or {}

        return {
            "status": request.status or "PENDING",
            "filters": filters_data,
            "source": request.source_type or "",
            "metrics": metrics or [],
            "graphs": graphs or [],
        }
    
    async def store_results(
    self,
    request_id: UUID,
    results: dict[str, float],
    ):
        rows = [
            AnalyticsResult(
                id=uuid.uuid4(),
                analytics_request_id=request_id,
                metric_name=metric,
                metric_value=value,
            )
            for metric, value in results.items()
        ]

        self.session.add_all(rows)
        await self.session.commit()

    async def update_status(
    self,
    request: AnalyticsRequest,
    status: str,
    ):
        request.status = status
        if status == "COMPLETED":
            request.completed_at = datetime.utcnow()

        self.session.add(request)
        await self.session.commit()

    async def fail_request(
    self,
    request_id: UUID,
    error: str,
    ):
        request = await self.session.get(AnalyticsRequest, request_id)
        request.status = "FAILED"
        request.error_message = error

        self.session.add(request)
        await self.session.commit()

    async def get_blob_url_from_db(
    self,
    file_id: int,
    ) -> str:
        result = await self.session.execute(
            select(ReportUpload.row_data)
            .where(ReportUpload.id == file_id)
        )
        row_data = result.scalar_one_or_none()

        if not row_data:
            raise ValueError("File not found")

        return row_data["blob_url"]
    
    async def get_request(self, request_id: uuid.UUID):
        stmt = select(AnalyticsRequest).where(
            AnalyticsRequest.id == request_id
        )
        result = await self.session.execute(stmt)
        request = result.scalar_one_or_none()
        if not request:
            raise HTTPException(
                status_code=404,
                detail=f"Analytics request {request_id} not found",
            )

        return request
    
    def apply_filters(self, df: pd.DataFrame, filters: dict | None) -> pd.DataFrame:
        if not filters:
            return df

        if filters.get("start_date") and "Date" in df.columns:
            df = df[df["Date"] >= filters["start_date"]]

        if filters.get("end_date") and "Date" in df.columns:
            df = df[df["Date"] <= filters["end_date"]]

        if filters.get("campaign_type") and "Campaign type" in df.columns:
            df = df[df["Campaign type"] == filters["campaign_type"]]

        return df

    def compute_metrics(
    self,
    df: pd.DataFrame,
    metrics: list[str],
    ) -> dict[str, float]:
        results = {}

        for metric in metrics:
            config = METRIC_REGISTRY.get(metric)
            if not config:
                raise ValueError(f"Unsupported metric: {metric}")

            required_cols = config.get("requires")
            if not required_cols:
                raise ValueError(f"Metric '{metric}' is missing 'requires' definition")

            values = {}

            for col in required_cols:
                if col not in df.columns:
                    raise ValueError(
                        f"Missing column '{col}' required for metric '{metric}'"
                    )

                # default aggregation strategy → SUM
                values[col] = df[col].sum()

            results[metric] = config["func"](**values)

        return results
    
    def calculate_histogram(self, df, column_name: str, bins: int = 10):

        values = df[column_name].dropna().astype(float)

        counts, bin_edges = np.histogram(values, bins=bins)

        return {
            "type": "histogram",
            "metric": column_name,
            "bins": bin_edges[:-1].tolist(),
            "counts": counts.tolist(),
        }
    
    def calculate_line_graph(self, df, date_column: str, metric_column: str):

        df[date_column] = pd.to_datetime(df[date_column])

        grouped = (
            df.groupby(date_column)[metric_column]
            .sum()
            .reset_index()
            .sort_values(date_column)
        )

        return {
            "type": "line",
            "metric": metric_column,
            "x": grouped[date_column].dt.strftime("%Y-%m-%d").tolist(),
            "y": grouped[metric_column].tolist(),
        }
    
    async def store_graphs(self, request_id, graphs: list[dict]):

        for graph in graphs:

            graph_record = AnalyticsGraph(
                id=uuid.uuid4(),
                analytics_request_id=request_id,
                graph_type=graph["type"],
                metric_name=graph["metric"],
                graph_data=graph,
            )

            self.session.add(graph_record)

        await self.session.commit()

    def generate_graphs(self, df, metrics):

        graphs = []

        for metric in metrics:

            if metric in df.columns:

                # Histogram
                graphs.append(
                    self.calculate_histogram(df, metric)
                )

                # Line graph (if date column exists)
                if "date" in df.columns:
                    graphs.append(
                        self.calculate_line_graph(df, "date", metric)
                    )

        return graphs

    async def process_and_store_campaigns(
    self,
    df: pl.DataFrame,
    request,
    ):
        """
        Process all unique campaigns and store their
        metrics, graphs, filters and blob file info.
        """

        if df is None or len(df) == 0:
            return

        if "campaign_id" not in df.columns:
            return

        if not isinstance(df, pl.DataFrame):
            df = pl.from_pandas(df)

        unique_campaigns = df.select("campaign_id").unique().to_series().to_list()

        for campaign_id in unique_campaigns:

            campaign_df = df.filter(pl.col("campaign_id") == campaign_id)

            names = (
                campaign_df["campaign_name"]
                .drop_nulls()
                .unique()
                .to_list()
                if "campaign_name" in campaign_df.columns
                else None
            )
            campaign_name = names[0] if names else None

            summary_metrics = await asyncio.to_thread(
                MetricsCalculator.calculate_summary_metrics,
                campaign_df,
            )

            valid_metrics = AnalyticsService.filter_valid_metrics(df, request.metrics)
            results = {}
            if valid_metrics:
                results = await asyncio.to_thread(
                    AnalyticsService.compute_metrics,
                    self,
                    campaign_df,
                    valid_metrics,
                )

            combined_metrics = {
                **summary_metrics,
                **results
            }

            graphs = await asyncio.to_thread(
                AnalyticsService.generate_campaign_graphs,
                campaign_df,
            )

            file_name = f"{request.source_type}{campaign_id}"

            local_file_path = await asyncio.to_thread(
                AnalyticsService.save_campaign_df_to_excel,
                campaign_df,
                file_name,
            )

            blob_url = await asyncio.to_thread(
                upload_file_to_blob,
                local_file_path,
                request.account_id,
            )

            file_info = {
                "filename": local_file_path,
                "blob_url": blob_url,
                "row_count": len(campaign_df),
            }

            required_cols = [
                "date", #optional google
                "impressions",
                "clicks",
                "cost",
                "conversions",
                "conversions_value", #optional google
                "reach", #optional fb
                "cpc",
                "ctr",
                "cpm", #optional fb
                "campaign_status",
                "currency",
            ]

            available_cols = [col for col in required_cols if col in campaign_df.columns]

            if available_cols:
                df_for_json = campaign_df.select(available_cols)

                if "date" in df_for_json.columns:
                    df_for_json = df_for_json.with_columns(
                        pl.col("date").cast(pl.Utf8)
                    )

                raw_data = await asyncio.to_thread(df_for_json.to_dicts)
            else:
                raw_data = []

            filters = request.filters or {}

            existing_stmt = select(CampaignAnalytics).where(
                CampaignAnalytics.client_id == request.account_id,
                CampaignAnalytics.profile_id == request.profile_id,
                CampaignAnalytics.source_type == request.source_type,
                CampaignAnalytics.filters["start_date"].astext == filters.get("start_date"),
                CampaignAnalytics.filters["end_date"].astext == filters.get("end_date"),
            )
            result = await self.session.execute(existing_stmt)
            matched_record = result.scalars().first()

            if matched_record:
                print("here in update")
                matched_record.metrics = combined_metrics
                matched_record.graphs = graphs
                matched_record.file_info = file_info
                matched_record.raw_data = raw_data
                matched_record.campaign_name = campaign_name
            else:
                print("here in create")
                campaign_record = CampaignAnalytics(
                    id=uuid.uuid4(),
                    analytics_request_id=request.id,
                    profile_id = request.profile_id,
                    client_id = request.account_id,
                    campaign_id=str(campaign_id),
                    campaign_name=campaign_name,
                    source_type=request.source_type,
                    metrics=combined_metrics,
                    graphs=graphs,
                    filters=request.filters or {},
                    file_info=file_info,
                    raw_data=raw_data,
                )
                self.session.add(campaign_record)

        await self.session.commit()

    async def get_filters(self, client_id: str):
        stmt = (
            select(AnalyticsRequest.filters)
            .where(AnalyticsRequest.account_id == client_id)
            .order_by(AnalyticsRequest.created_at.desc())
        )

        result = await self.session.execute(stmt)

        filters_list = [row.filters for row in result.all()]

        return filters_list

    async def get_campaign(self, client_id: str, campaign_id: str, start_date: str, end_date: str):
        stmt = (
            select(CampaignAnalytics)
            .where(CampaignAnalytics.client_id == client_id,
                CampaignAnalytics.campaign_id == campaign_id,
                CampaignAnalytics.filters["start_date"].astext == start_date,
                CampaignAnalytics.filters["end_date"].astext == end_date,
            )
        )

        data = await self.session.execute(stmt)
        campaign = data.scalar_one_or_none()

        if not campaign:
            raise HTTPException(status_code=404, detail="No Data Found")

        return campaign
    
    async def calculate_data_more_than_one_day(self, client_id: str, campaign_id: str, start_dt: date, end_dt: date):
        stmt = (
        select(CampaignAnalytics)
            .where(
                CampaignAnalytics.client_id == client_id,
                CampaignAnalytics.campaign_id == campaign_id,
                cast(CampaignAnalytics.filters["start_date"].astext, Date) >= start_dt,
                cast(CampaignAnalytics.filters["end_date"].astext, Date) <= end_dt,
            )
        )

        result = await self.session.execute(stmt)
        campaigns = result.scalars().all()

        if not campaigns:
            return {}
        
        all_raw_data = []

        for row in campaigns:
            if row.raw_data:
                if isinstance(row.raw_data, list):
                    for record in row.raw_data:
                        if isinstance(record, dict):
                            record_copy = {**record, "campaign_id": row.campaign_id}
                            all_raw_data.append(record_copy)
                else:
                    if isinstance(row.raw_data, dict):
                        record_copy = {**row.raw_data, "campaign_id": row.campaign_id}
                        all_raw_data.append(record_copy)

        if not all_raw_data:
            return {}
        
        currency = (
            all_raw_data[0].get("currency")
            if all_raw_data
            and isinstance(all_raw_data[0], dict)
            and all_raw_data[0].get("currency")
            else "INR"
        )

        df = pd.DataFrame(all_raw_data)

        #Comparision data
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"])
        start = pd.to_datetime(start_dt)
        end = pd.to_datetime(end_dt)

        delta = (end - start).days + 1

        previous_start = start - timedelta(days=delta)
        previous_end = start - timedelta(days=1)
        current_df = df[(df["date"] >= start) & (df["date"] <= end)]

        previous_df = df[
            (df["date"] >= previous_start) & (df["date"] <= previous_end)
        ]

        if previous_df.empty:
            previous = {"leads": 0, "spend": 0, "ctr": 0, "cpl": 0}

        def aggregate(df):
            leads = df.get("conversions", pd.Series()).sum()
            spend = df.get("cost", pd.Series()).sum()
            clicks = df.get("clicks", pd.Series()).sum()
            impressions = df.get("impressions", pd.Series()).sum()

            ctr = (clicks / impressions) if impressions else 0
            cpl = (spend / leads) if leads else 0

            return {
                "leads": leads,
                "spend": spend,
                "ctr": ctr,
                "cpl": cpl,
            }
        
        def pct_change(curr, prev):
            if prev == 0:
                return 0
            return ((curr - prev) / prev) * 100
        
        current = aggregate(current_df)
        previous = aggregate(previous_df)

        comparison_metrics = {
            "leads": {
                "current": current["leads"],
                "previous": previous["leads"],
                "change": pct_change(current["leads"], previous["leads"]),
            },
            "spend": {
                "current": current["spend"],
                "previous": previous["spend"],
                "change": pct_change(current["spend"], previous["spend"]),
            },
            "cpl": {
                "current": current["cpl"],
                "previous": previous["cpl"],
                "change": pct_change(current["cpl"], previous["cpl"]),
            },
            "ctr": {
                "current": current["ctr"],
                "previous": previous["ctr"],
                "change": pct_change(current["ctr"], previous["ctr"]),
            },
        }

        comparison_graphs = [
            {
                "graph_type": "comparison",
                "metric_name": key,
                "graph_data": value
            }
            for key, value in comparison_metrics.items()
        ]

        metrics = []
        if campaigns[0].source_type == 'google_analytics':
            metrics = ['ctr', 'conversion_rate', 'cpc', 'cpm']

        if campaigns[0].source_type == 'facebook_ads':
            metrics = ['ctr', 'conversion_rate', 'cpc', 'cpm']
        
        valid_metrics = AnalyticsService.filter_valid_metrics(df, metrics)
        results = {}
        if valid_metrics:
            results = AnalyticsService.compute_metrics(self, df, valid_metrics)

        graphs = AnalyticsService.generate_graphs(self, df, valid_metrics)
        summary_metrics = MetricsCalculator.calculate_summary_metrics(df)
        combined_metrics = {
            **summary_metrics,
            **results
        }
        return {
            "client_id": client_id,
            "campaign_id": campaign_id,
            "profile_id": campaigns[0].profile_id,
            "currency": currency,
            "campaign_name": campaigns[0].campaign_name,
            "source_type": campaigns[0].source_type,
            "metrics": combined_metrics,
            "graphs": graphs,
            "comparison_metrics": comparison_metrics,
            "comparison_graphs": comparison_graphs,
            "filters": {
                "start_date": start_dt,
                "end_date": end_dt
            }
        }

    async def get_dashboard(self, client_id: str, profile_id: str, source_type: Optional[str] = None, start_date: Optional[str] = None, end_date: Optional[str] = None):
        try:
            stmt = select(AnalyticsRequest).where(
                AnalyticsRequest.account_id == client_id,
                AnalyticsRequest.profile_id == profile_id
            )

            if source_type:
                stmt = stmt.where(
                    AnalyticsRequest.source_type == source_type
                )

            if start_date and end_date:
                stmt = stmt.where(
                    AnalyticsRequest.filters.op("->>")("start_date") == start_date,
                    AnalyticsRequest.filters.op("->>")("end_date") == end_date,
                )

            stmt = stmt.order_by(AnalyticsRequest.created_at.desc())

            result = await self.session.execute(stmt)
            analytics_request = result.scalars().first()
            if analytics_request:
                metrics_stmt = select(AnalyticsResult).where(
                    AnalyticsResult.analytics_request_id == analytics_request.id
                )

                metrics_result = await self.session.execute(metrics_stmt)
                metrics = metrics_result.scalars().all()

                graphs_stmt = select(AnalyticsGraph).where(
                    AnalyticsGraph.analytics_request_id == analytics_request.id
                )

                graphs_result = await self.session.execute(graphs_stmt)
                graphs = graphs_result.scalars().all()

                return {
                    "id": analytics_request.id,
                    "client_id": analytics_request.account_id,
                    "source_type": analytics_request.source_type,
                    "filters": analytics_request.filters,
                    "metrics": [
                        {
                            "metric_name": m.metric_name,
                            "metric_value": m.metric_value,
                            "computed_at": m.computed_at,
                        }
                        for m in metrics
                    ],
                    "graphs": [
                        {
                            "graph_type": g.graph_type,
                            "metric_name": g.metric_name,
                            "graph_data": g.graph_data,
                            "created_at": g.created_at,
                        }
                        for g in graphs
                    ],
                }

            if not analytics_request:
                print('here in fallback')
                if not source_type:
                    source_type = 'google_analytics'
                campaigns = await AnalyticsService.calculate_all_campaigns_data(self, client_id, profile_id, source_type, start_date, end_date)
                return campaigns

            if not analytics_request and not campaigns:
                raise HTTPException(
                    status_code=404,
                    detail="No dashboard data found for this client",
                )

            

        except SQLAlchemyError as e:
            raise HTTPException(
                status_code=500,
                detail=f"Database error: {str(e)}",
            )


    async def get_dashboard_by_profile(self, client_id: str, profile_id: str, source_type: Optional[str] = None, start_date: Optional[str] = None, end_date: Optional[str] = None):
        try:
            stmt = select(AnalyticsRequest).where(
                AnalyticsRequest.account_id == client_id,
                AnalyticsRequest.profile_id == profile_id
            )

            if source_type:
                stmt = stmt.where(
                    AnalyticsRequest.source_type == source_type
                )

            if start_date and end_date:
                stmt = stmt.where(
                    AnalyticsRequest.filters.op("->>")("start_date") == start_date,
                    AnalyticsRequest.filters.op("->>")("end_date") == end_date,
                )

            stmt = stmt.order_by(AnalyticsRequest.created_at.desc())

            result = await self.session.execute(stmt)
            analytics_request = result.scalars().first()
            if analytics_request:
                metrics_stmt = select(AnalyticsResult).where(
                    AnalyticsResult.analytics_request_id == analytics_request.id
                )

                metrics_result = await self.session.execute(metrics_stmt)
                metrics = metrics_result.scalars().all()

                graphs_stmt = select(AnalyticsGraph).where(
                    AnalyticsGraph.analytics_request_id == analytics_request.id
                )

                graphs_result = await self.session.execute(graphs_stmt)
                graphs = graphs_result.scalars().all()

                return {
                    "id": analytics_request.id,
                    "client_id": analytics_request.account_id,
                    "source_type": analytics_request.source_type,
                    "filters": analytics_request.filters,
                    "metrics": [
                        {
                            "metric_name": m.metric_name,
                            "metric_value": m.metric_value,
                            "computed_at": m.computed_at,
                        }
                        for m in metrics
                    ],
                    "graphs": [
                        {
                            "graph_type": g.graph_type,
                            "metric_name": g.metric_name,
                            "graph_data": g.graph_data,
                            "created_at": g.created_at,
                        }
                        for g in graphs
                    ],
                }

            if not analytics_request:
                print('here in fallback')
                if not source_type:
                    source_type = 'google_analytics'
                campaigns = await AnalyticsService.calculate_all_campaigns_data(self, client_id, profile_id, source_type, start_date, end_date)
                return campaigns

            if not analytics_request and not campaigns:
                raise HTTPException(
                    status_code=404,
                    detail="No dashboard data found for this client",
                )

            

        except SQLAlchemyError as e:
            raise HTTPException(
                status_code=500,
                detail=f"Database error: {str(e)}",
            )

    @staticmethod
    def save_campaign_df_to_excel(df, source_type: str) -> str:
        temp_dir = f"/tmp/{source_type}"
        os.makedirs(temp_dir, exist_ok=True)

        path = f"{temp_dir}.xlsx"
        if isinstance(df, pl.DataFrame):
            df = df.to_pandas()
        df.to_excel(path, index=False)

        return path

    @staticmethod
    def generate_campaign_graphs(df: pl.DataFrame):

        graphs = []

        numeric_cols = [
            col for col in df.columns
            if df[col].dtype in [pl.Float64, pl.Int64]
        ]

        for col in numeric_cols:

            # Histogram
            values = df[col].drop_nulls().to_list()

            if len(values) > 0:
                import numpy as np
                counts, bins = np.histogram(values, bins=10)

                graphs.append({
                    "type": "histogram",
                    "metric": col,
                    "bins": bins[:-1].tolist(),
                    "counts": counts.tolist(),
                })

            # Line graph (if date present)
            if "date" in df.columns:

                grouped = (
                    df.group_by("date")
                    .agg(pl.col(col).sum())
                    .sort("date")
                )

                graphs.append({
                    "type": "line",
                    "metric": col,
                    "x": grouped["date"].cast(pl.Utf8).to_list(),
                    "y": grouped[col].to_list(),
                })

        return graphs

    async def get_campaign_list(self, client_id: str, profile_id: str, source_type: Optional[str] = None):

        stmt = select(
            CampaignAnalytics.campaign_id,
            CampaignAnalytics.profile_id,
            CampaignAnalytics.campaign_name,
            CampaignAnalytics.filters,
            CampaignAnalytics.source_type,
            CampaignAnalytics.raw_data,
        ).where(CampaignAnalytics.client_id == client_id)

        if source_type:
            stmt = stmt.where(
                CampaignAnalytics.source_type == source_type
            )

        result = await self.session.execute(stmt)

        campaigns = [
            {
                "campaign_id": row.campaign_id,
                "campaign_name": row.campaign_name,
                "source_type": row.source_type,
                "filters": row.filters,
                "status": row.raw_data[0].get("campaign_status") if row.raw_data else None
            }
            for row in result.all()
        ]

        return campaigns
    
    @staticmethod
    def filter_valid_metrics(df, requested_metrics: list[str]) -> list[str]:
        valid_metrics = []
        available_columns = set(df.columns)

        for metric in requested_metrics:
            metric_config = METRIC_REGISTRY.get(metric)

            if not metric_config:
                continue

            required_columns = set(metric_config["requires"])

            if required_columns.issubset(available_columns):
                valid_metrics.append(metric)
            else:
                missing = required_columns - available_columns
                logger.info(
                    f"Skipping metric '{metric}' — missing columns: {missing}"
                )

        return valid_metrics
    
    async def log_retry_attempt(self, request_id, attempt, error):
        retry_log = AnalyticsRetryLog(
            request_id=request_id,
            attempt_number=attempt,
            error_message=error
        )
        self.session.add(retry_log)
        await self.session.commit()

    async def send_data_to_ai(self, client_id: str, campaign_id: str, start_dt: date, end_dt: date):
        data = await AnalyticsService.calculate_data_more_than_one_day(self, client_id, campaign_id, start_dt, end_dt)
        cleaned_data = AnalyticsService.clean_numpy_types(data)

        report = CampaignReport(**cleaned_data)
        markdown_data = report.to_markdown()
        return {
            "markdown_data": markdown_data,
            "data": data
        }

    @staticmethod
    def clean_numpy_types(data):
        if isinstance(data, dict):
            return {k: AnalyticsService.clean_numpy_types(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [AnalyticsService.clean_numpy_types(v) for v in data]
        elif isinstance(data, np.generic):
            return data.item()
        else:
            return data

    async def store_ai_reports(
        self,
        campaign_id: str,
        client_id: str,
        profile_id: str,
        data: Any,
        content: str,
        alerts: List,
    ) -> None:
        """
        Store AI generated alerts into database.

        Args:
            campaign_id: Campaign ID
            client_id: Client ID
            alerts: List of AlertItem (Pydantic objects)
        """

        if not alerts and data and content:
            return

        try:
            ai_reports = [
                AIReport(
                    campaign_id=campaign_id,
                    client_id=client_id,
                    profile_id=profile_id,
                    date=datetime.utcnow(),
                    alert=alert_item.model_dump(mode="json"),
                    report={
                        "data": json_safe(data),
                        "content": content
                    },
                )
                for alert_item in alerts
            ]

            self.session.add_all(ai_reports)
            await self.session.commit()

        except Exception as e:
            await self.session.rollback()
            raise e

    async def get_alert_list(self, client_id: str):

        stmt = select(
            AIReport.id,
            AIReport.client_id,
            AIReport.alert,
            AIReport.alert_action,
            AIReport.campaign_id,
            AIReport.profile_id
        ).where(AIReport.client_id == client_id)

        result = await self.session.execute(stmt)
        alerts = result.mappings().all()

        return alerts
    
    async def get_alert(self, client_id: str, alert_id: str):
        stmt = (
            select(
                AIReport.id,
                AIReport.client_id,
                AIReport.alert,
                AIReport.alert_action,
                AIReport.campaign_id,
                AIReport.profile_id
            )
            .where(AIReport.id == alert_id,
                AIReport.client_id == client_id,
            )
        )

        data = await self.session.execute(stmt)
        alert = data.mappings().one_or_none()

        if not alert:
            raise HTTPException(status_code=404, detail="No Data Found")

        return alert
    
    async def delete_ai_report(self, report_id: str):
        stmt = select(AIReport).where(AIReport.id == report_id)
        result = await self.session.execute(stmt)
        report = result.scalar_one_or_none()

        if not report:
            raise HTTPException(status_code=404, detail="Report not found")

        await self.session.execute(
            delete(AIReport).where(AIReport.id == report_id)
        )
        await self.session.commit()

        return {
            "id": report_id,
            "message": "Report deleted successfully"
        }

    async def get_ai_report_list(self, client_id: str):

        stmt = select(
            AIReport
        ).where(AIReport.client_id == client_id)

        result = await self.session.execute(stmt)
        reports = result.scalars().all()

        return reports
    
    async def get_ai_report(self, client_id: str, report_id: str):
        stmt = (
            select(
                AIReport
            )
            .where(AIReport.id == report_id,
                AIReport.client_id == client_id,
            )
        )

        data = await self.session.execute(stmt)
        report = data.scalar_one_or_none()

        if not report:
            raise HTTPException(status_code=404, detail="No Data Found")

        return report

    async def update_alert_action(
        self,
        client_id: str,
        report_id: str,
        action: str
    ):
        allowed_actions = {"open", "acknowledged", "dismissed"}

        if action not in allowed_actions:
            raise HTTPException(status_code=400, detail="Invalid alert action")

        result = await self.session.execute(
            update(AIReport)
            .where(AIReport.id == report_id)
            .values(alert_action=action)
            .execution_options(synchronize_session="fetch")
        )

        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="AI Report not found")

        await self.session.commit()

        return {
            "id": report_id,
            "message": "Alert action updated successfully"
        }

    @staticmethod
    def get_current_data(base_df: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
        """Return rows whose date falls within [start, end]."""
        mask = (base_df["date"] >= start) & (base_df["date"] <= end)
        return base_df[mask].copy()
 
    @staticmethod
    def get_previous_data(base_df: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
        """
        Return rows for the period immediately before [start, end].
        The previous window has the same length as the current window.
        e.g. current = 26-Oct → 27-Oct (2 days)
             previous = 24-Oct → 25-Oct (2 days)
        """
        delta = (end - start).days + 1          # number of days in current window
        previous_end   = start - timedelta(days=1)
        previous_start = previous_end - timedelta(days=delta - 1)
 
        mask = (base_df["date"] >= previous_start) & (base_df["date"] <= previous_end)
        return base_df[mask].copy()

    @staticmethod
    def _aggregate(df: pd.DataFrame) -> dict:
        """Compute summary stats for a slice of the campaign DataFrame."""
        if df.empty:
            return {"leads": 0, "spend": 0.0, "ctr": 0.0, "cpl": 0.0}
 
        leads       = df["conversions"].sum()   if "conversions"  in df.columns else 0
        spend       = df["cost"].sum()          if "cost"         in df.columns else 0.0
        clicks      = df["clicks"].sum()        if "clicks"       in df.columns else 0
        impressions = df["impressions"].sum()   if "impressions"  in df.columns else 0
 
        ctr = (clicks / impressions * 100) if impressions else 0.0   # percentage
        cpl = (spend  / leads)             if leads       else 0.0
 
        return {
            "leads":  leads,
            "spend":  spend,
            "ctr":    ctr,
            "cpl":    cpl,
        }
 
    @staticmethod
    def _pct_change(curr, prev) -> float:
        if prev == 0:
            return 0.0
        return round(((curr - prev) / prev) * 100, 2)
    
    async def calculate_all_campaigns_data(self, client_id: str, profile_id: str, source_type: str, start_date: Optional[str] = None, end_date: Optional[str] = None):
        stmt = (
        select(CampaignAnalytics)
            .where(
                CampaignAnalytics.client_id == client_id,
                CampaignAnalytics.profile_id == profile_id,
                CampaignAnalytics.source_type == source_type
            )
        )

        result = await self.session.execute(stmt)
        campaigns = result.scalars().all()

        if not campaigns:
            return {}

        start = pd.Timestamp(start_date)
        end   = pd.Timestamp(end_date)

        delta          = (end - start).days + 1
        extended_start = start - timedelta(days=delta)

        all_raw_data: list[dict] = []
 
        for row in campaigns:
            if not row.raw_data:
                continue
 
            records = row.raw_data if isinstance(row.raw_data, list) else [row.raw_data]
 
            for record in records:
                if not isinstance(record, dict):
                    continue
 
                record_date = pd.to_datetime(record.get("date"), errors="coerce")

                if pd.isna(record_date):
                    continue

                if extended_start <= record_date <= end:
                    all_raw_data.append({**record, "campaign_id": row.campaign_id})
 
        if not all_raw_data:
            return {}
        
        currency = (
            all_raw_data[0].get("currency")
            if all_raw_data
            and isinstance(all_raw_data[0], dict)
            and all_raw_data[0].get("currency")
            else "INR"
        )

        base_df = pd.DataFrame(all_raw_data)
        base_df = base_df.drop_duplicates(subset=["campaign_id", "date"])
        base_df["date"] = pd.to_datetime(base_df["date"], errors="coerce")
        base_df = base_df.dropna(subset=["date"])

        # current_df  = self.get_current_data(base_df, start, end)
        # previous_df = self.get_previous_data(base_df, start, end)

        # current  = self._aggregate(current_df)
        # previous = self._aggregate(previous_df)

        # comparison_metrics = {
        #     metric: {
        #         "current":  current[metric],
        #         "previous": previous[metric],
        #         "change":   self._pct_change(current[metric], previous[metric]),
        #     }
        #     for metric in ("leads", "spend", "cpl", "ctr")
        # }
 
        # comparison_graphs = [
        #     {
        #         "graph_type":  "comparison",
        #         "metric_name": key,
        #         "graph_data":  value,
        #     }
        #     for key, value in comparison_metrics.items()
        # ]

        # main_df = current_df.copy()
        main_df = self.get_current_data(base_df, start, end)

        if main_df.empty:
            return {
                "client_id": client_id,
                "source_type": source_type,
                "message": "No data found for the selected date range",
                "filters": {
                    "start_date": start_date,
                    "end_date": end_date
                },
                "metrics": {},
                "graphs": []
            }

        metrics = ['ctr', 'conversion_rate', 'cpc', 'cpm']
        valid_metrics = AnalyticsService.filter_valid_metrics(main_df, metrics)
        results = {}
        if valid_metrics:
            results = AnalyticsService.compute_metrics(self, main_df, valid_metrics)

        graphs = AnalyticsService.generate_graphs(self, main_df, valid_metrics)
        summary_metrics = MetricsCalculator.calculate_summary_metrics(main_df)
        combined_metrics = {
            **summary_metrics,
            **results
        }
        
        return {
            "client_id": client_id,
            # "profile_id": campaigns[0].profile_id,
            "currency": currency,
            "source_type": source_type,
            "metrics": combined_metrics,
            "graphs": graphs,
            "filters": {
                "start_date": start_date,
                "end_date": end_date
            },
            # "comparison_metrics": comparison_metrics,
            # "comparison_graphs": comparison_graphs,
        }

    async def calculate_dashboard_comparison_metrics(self, client_id: str, profile_id: str, source_type: str, start_date: str, end_date: str, previous_start_date: str, previous_end_date: str):
        stmt = (
        select(CampaignAnalytics)
            .where(
                CampaignAnalytics.client_id == client_id,
                CampaignAnalytics.profile_id == profile_id,
                CampaignAnalytics.source_type == source_type
            )
        )

        result = await self.session.execute(stmt)
        campaigns = result.scalars().all()

        if not campaigns:
            return {}

        all_raw_data: list[dict] = []
 
        for row in campaigns:
            if not row.raw_data:
                continue
 
            records = row.raw_data if isinstance(row.raw_data, list) else [row.raw_data]
 
            for record in records:
                if not isinstance(record, dict):
                    continue
 
                record_date = pd.to_datetime(record.get("date"), errors="coerce")

                if pd.isna(record_date):
                    continue

                all_raw_data.append({**record, "campaign_id": row.campaign_id})
 
        if not all_raw_data:
            return {}
        
        currency = (
            all_raw_data[0].get("currency")
            if all_raw_data
            and isinstance(all_raw_data[0], dict)
            and all_raw_data[0].get("currency")
            else "INR"
        )
        base_df = pd.DataFrame(all_raw_data)
        base_df = base_df.drop_duplicates(subset=["campaign_id", "date"])
        base_df["date"] = pd.to_datetime(base_df["date"], errors="coerce")
        base_df = base_df.dropna(subset=["date"])

        start = pd.Timestamp(start_date)
        end   = pd.Timestamp(end_date)
        previous_start = pd.Timestamp(previous_start_date)
        previous_end   = pd.Timestamp(previous_end_date)

        current_df  = self.get_current_data(base_df, start, end)
        previous_df = self.get_previous_data(base_df, previous_start, previous_end)

        current  = self._aggregate(current_df)
        previous = self._aggregate(previous_df)

        comparison_metrics = {
            metric: {
                "current":  current[metric],
                "previous": previous[metric],
                "change":   self._pct_change(current[metric], previous[metric]),
            }
            for metric in ("leads", "spend", "cpl", "ctr")
        }
 
        comparison_graphs = [
            {
                "graph_type":  "comparison",
                "metric_name": key,
                "graph_data":  value,
            }
            for key, value in comparison_metrics.items()
        ]

        return {
            "client_id": client_id,
            # "profile_id": campaigns[0].profile_id,
            "currency": currency,
            "source_type": source_type,
            "filters": {
                "start_date": start_date,
                "end_date": end_date,
                "previous_start_date": previous_start_date,
                "previous_end_date": previous_end_date
            },
            "comparison_metrics": comparison_metrics,
            "comparison_graphs": comparison_graphs,
        }

    async def calculate_campaign_comparison_metrics(self, client_id: str, campaign_id: str, start_date: str, end_date: str, previous_start_date: str, previous_end_date: str):
        stmt = (
        select(CampaignAnalytics)
            .where(
                CampaignAnalytics.client_id == client_id,
                CampaignAnalytics.campaign_id == campaign_id,
                cast(CampaignAnalytics.filters["start_date"].astext, Date) >= start_date,
                cast(CampaignAnalytics.filters["end_date"].astext, Date) <= end_date,
            )
        )

        result = await self.session.execute(stmt)
        campaigns = result.scalars().all()

        if not campaigns:
            return {
            "client_id": client_id,
            "campaign_id": campaign_id,
            "message": "Campaign Not Found",
            "filters": {
                "start_date": start_date,
                "end_date": end_date,
                "previous_start_date": previous_start_date,
                "previous_end_date": previous_end_date
            }
        }
        
        all_raw_data = []

        for row in campaigns:
            if row.raw_data:
                if isinstance(row.raw_data, list):
                    for record in row.raw_data:
                        if isinstance(record, dict):
                            record_copy = {**record, "campaign_id": row.campaign_id}
                            all_raw_data.append(record_copy)
                else:
                    if isinstance(row.raw_data, dict):
                        record_copy = {**row.raw_data, "campaign_id": row.campaign_id}
                        all_raw_data.append(record_copy)

        if not all_raw_data:
            return {}
        
        currency = (
            all_raw_data[0].get("currency")
            if all_raw_data
            and isinstance(all_raw_data[0], dict)
            and all_raw_data[0].get("currency")
            else "INR"
        )

        df = pd.DataFrame(all_raw_data)

        #Comparision data
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"])
        start = pd.to_datetime(start_date)
        end = pd.to_datetime(end_date)

        current_df = df[(df["date"] >= start) & (df["date"] <= end)]

        previous_df = df[
            (df["date"] >= previous_start_date) & (df["date"] <= previous_end_date)
        ]

        if previous_df.empty:
            previous = {"leads": 0, "spend": 0, "ctr": 0, "cpl": 0}

        def aggregate(df):
            leads = df.get("conversions", pd.Series()).sum()
            spend = df.get("cost", pd.Series()).sum()
            clicks = df.get("clicks", pd.Series()).sum()
            impressions = df.get("impressions", pd.Series()).sum()

            ctr = (clicks / impressions) if impressions else 0
            cpl = (spend / leads) if leads else 0

            return {
                "leads": leads,
                "spend": spend,
                "ctr": ctr,
                "cpl": cpl,
            }
        
        def pct_change(curr, prev):
            if prev == 0:
                return 0
            return ((curr - prev) / prev) * 100
        
        current = aggregate(current_df)
        previous = aggregate(previous_df)

        comparison_metrics = {
            "leads": {
                "current": current["leads"],
                "previous": previous["leads"],
                "change": pct_change(current["leads"], previous["leads"]),
            },
            "spend": {
                "current": current["spend"],
                "previous": previous["spend"],
                "change": pct_change(current["spend"], previous["spend"]),
            },
            "cpl": {
                "current": current["cpl"],
                "previous": previous["cpl"],
                "change": pct_change(current["cpl"], previous["cpl"]),
            },
            "ctr": {
                "current": current["ctr"],
                "previous": previous["ctr"],
                "change": pct_change(current["ctr"], previous["ctr"]),
            },
        }

        comparison_graphs = [
            {
                "graph_type": "comparison",
                "metric_name": key,
                "graph_data": value
            }
            for key, value in comparison_metrics.items()
        ]
        return {
            "client_id": client_id,
            "campaign_id": campaign_id,
            "profile_id": campaigns[0].profile_id,
            "currency": currency,
            "campaign_name": campaigns[0].campaign_name,
            "source_type": campaigns[0].source_type,
            "comparison_metrics": comparison_metrics,
            "comparison_graphs": comparison_graphs,
            "filters": {
                "start_date": start_date,
                "end_date": end_date,
                "previous_start_date": previous_start_date,
                "previous_end_date": previous_end_date
            }
        }

