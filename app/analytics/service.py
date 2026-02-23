"""Service for analytics data aggregation and processing."""

import os
import asyncio
from datetime import date, datetime, timedelta
from typing import Any, Optional, List, Dict
import uuid
import warnings
import anyio
import json

from fastapi import HTTPException, UploadFile
import numpy as np
import pandas as pd
import polars as pl
from sqlalchemy import Date, cast, delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from uuid import UUID

from app.analytics.metric_registry import METRIC_REGISTRY
from app.analytics.models import AnalyticsGraph, AnalyticsRequest, AnalyticsResult, CampaignAnalytics, ReportUpload, MarketingMetric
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
from app.cache import analytics_cache

logger = get_logger(__name__)


class AnalyticsService:
    """Service for coordinating analytics data fetching and processing."""

    def __init__(
        self,
        session: AsyncSession,
        facebook_client: FacebookAdsClient | None = None,
        google_ads_client: GoogleAdsClient | None = None,
        semrush_client: SEMrushClient | None = None,
    ):
        self.session = session
        self.facebook_client = facebook_client or FacebookAdsClient()
        self.google_ads_client = google_ads_client or GoogleAdsClient()
        self.semrush_client = semrush_client or SEMrushClient()
        self.calculator = MetricsCalculator()

    async def get_dashboard_metrics(
        self, start_date: date, end_date: date
    ) -> DashboardMetrics:
        """
        Get aggregated metrics for the dashboard, optimized with single-query fetch and caching.
        """
        # Check cache first
        cache_key = f"dashboard:{start_date}:{end_date}"
        if cache_key in analytics_cache:
            logger.info("dashboard_metrics_cache_hit", key=cache_key)
            return DashboardMetrics(**analytics_cache[cache_key])

        duration = end_date - start_date
        prev_start = start_date - timedelta(days=1) - duration
        
        # Fetch data for both periods in a single query
        raw_metrics = await self._fetch_metrics_from_db(prev_start, end_date)
        
        if not raw_metrics:
            return DashboardMetrics(
                total_spend=0.0, total_revenue=0.0, total_conversions=0.0,
                total_clicks=0, total_impressions=0, ctr=0.0, cpc=0.0, cpm=0.0,
                conversion_rate=0.0, cpa=0.0, roas=0.0, aov=0.0, cac=0.0,
            )

        def _process():
            df = pl.DataFrame([m.model_dump() for m in raw_metrics])
            
            # Split into current and previous
            curr_df = df.filter(pl.col("date") >= start_date)
            prev_df = df.filter(pl.col("date") < start_date)
            
            curr_totals = curr_df.select([
                pl.col("cost").sum().alias("spend"),
                pl.col("revenue").sum(),
                pl.col("conversions").sum(),
                pl.col("clicks").sum(),
                pl.col("impressions").sum(),
            ]).to_dicts()[0] if not curr_df.is_empty() else None
            
            prev_totals = prev_df.select([
                pl.col("cost").sum().alias("spend"),
                pl.col("revenue").sum(),
                pl.col("conversions").sum(),
                pl.col("clicks").sum(),
                pl.col("impressions").sum(),
            ]).to_dicts()[0] if not prev_df.is_empty() else None
            
            return curr_totals, prev_totals

        totals, prev_totals = await asyncio.to_thread(_process)
        
        if not totals:
             return DashboardMetrics(total_spend=0.0, total_revenue=0.0, total_conversions=0.0, total_clicks=0, total_impressions=0, ctr=0.0, cpc=0.0, cpm=0.0, conversion_rate=0.0, cpa=0.0, roas=0.0, aov=0.0, cac=0.0)

        # Calculate derived metrics
        ctr = self.calculator.calculate_ctr(totals["impressions"], totals["clicks"])
        cpc = self.calculator.calculate_cpc(totals["spend"], totals["clicks"])
        cpm = self.calculator.calculate_cpm(totals["spend"], totals["impressions"])
        conversion_rate = self.calculator.calculate_conversion_rate(totals["conversions"], totals["clicks"])
        roas = self.calculator.calculate_roas(totals["revenue"], totals["spend"])
        cac = self.calculator.calculate_cac(totals["spend"], totals["conversions"])
        aov = self.calculator.calculate_aov(totals["revenue"], totals["conversions"])
        
        comparison = None
        if prev_totals:
             comparison = {}
             metrics_map = {"spend": "spend", "revenue": "revenue", "conversions": "conversions", "clicks": "clicks", "impressions": "impressions"}
             for metric_name, key in metrics_map.items():
                 curr_val, prev_val = totals[key], prev_totals[key]
                 pct = (curr_val - prev_val) / prev_val * 100 if prev_val != 0 else 0.0
                 comparison[metric_name] = {"value": prev_val, "change": curr_val - prev_val, "percentage": pct}

        result = DashboardMetrics(
            total_spend=totals["spend"], total_revenue=totals["revenue"], total_conversions=totals["conversions"],
            total_clicks=totals["clicks"], total_impressions=totals["impressions"], ctr=ctr, cpc=cpc, cpm=cpm,
            conversion_rate=conversion_rate, cpa=cac, roas=roas, aov=aov, cac=cac, previous_period_comparison=comparison
        )
        
        # Cache result
        analytics_cache[cache_key] = result.model_dump()
        return result

    async def get_trend_data(self, start_date: date, end_date: date, interval: str = "day") -> TrendData:
        raw_metrics = await self._fetch_metrics_from_db(start_date, end_date)
        if not raw_metrics:
            return TrendData(interval=interval, data=[])
        def _process():
            df = pl.DataFrame([m.model_dump() for m in raw_metrics])
            upsample_interval = {"week": "1w", "month": "1mo"}.get(interval, "1d")
            df = df.with_columns(pl.col("date").dt.truncate(upsample_interval).alias("period") if interval != "day" else pl.col("date").alias("period"))
            aggregated = df.group_by("period").agg([pl.col("cost").sum().alias("spend"), pl.col("revenue").sum(), pl.col("conversions").sum(), pl.col("clicks").sum(), pl.col("impressions").sum()]).sort("period")
            return aggregated.upsample(time_column="period", every=upsample_interval).with_columns([pl.col(c).fill_null(0.0) for c in ["spend", "revenue", "conversions", "clicks", "impressions"]]).to_dicts()
        rows = await asyncio.to_thread(_process)
        return TrendData(interval=interval, data=[TrendPoint(date=r["period"], spend=r["spend"], revenue=r["revenue"], conversions=r["conversions"], clicks=r["clicks"], impressions=r["impressions"], roas=self.calculator.calculate_roas(r["revenue"], r["spend"])) for r in rows])

    async def get_platform_performance(self, start_date: date, end_date: date) -> list[PlatformPerformance]:
        raw_metrics = await self._fetch_metrics_from_db(start_date, end_date)
        if not raw_metrics: return []
        def _process():
            df = pl.DataFrame([m.model_dump() for m in raw_metrics])
            return df.group_by("source").agg([pl.col("cost").sum().alias("spend"), pl.col("revenue").sum(), pl.col("conversions").sum(), pl.col("clicks").sum(), pl.col("impressions").sum()]).to_dicts()
        rows = await asyncio.to_thread(_process)
        return [PlatformPerformance(platform=r["source"], spend=r["spend"], revenue=r["revenue"], conversions=r["conversions"], clicks=r["clicks"], impressions=r["impressions"], roas=self.calculator.calculate_roas(r["revenue"], r["spend"]), cpa=self.calculator.calculate_cac(r["spend"], r["conversions"]), ctr=self.calculator.calculate_ctr(r["impressions"], r["clicks"]), cpc=self.calculator.calculate_cpc(r["spend"], r["clicks"])) for r in rows]

    async def get_campaign_performance(self, start_date: date, end_date: date, sort_by: str = "spend", order: str = "desc", limit: int | None = None, campaign_ids: list[str] | None = None, sources: list[str] | None = None) -> list[CampaignPerformance]:
        raw_metrics = await self._fetch_metrics_from_db(start_date, end_date)
        if not raw_metrics: return []
        def _process():
            df = pl.DataFrame([m.model_dump() for m in raw_metrics])
            if campaign_ids: df = df.filter(pl.col("campaign_id").is_in(campaign_ids))
            if sources: df = df.filter(pl.col("source").is_in(sources))
            if df.is_empty(): return []
            res = self.calculator.process_campaign_metrics(df.group_by(["campaign_id", "campaign_name", "source"]).agg([pl.col("cost").sum(), pl.col("revenue").sum(), pl.col("conversions").sum(), pl.col("clicks").sum(), pl.col("impressions").sum()]).to_dicts()).rename({"cost": "spend"})
            if sort_by in res.columns: res = res.sort(sort_by, descending=(order.lower() == "desc"))
            return res.head(limit).to_dicts() if limit else res.to_dicts()
        rows = await asyncio.to_thread(_process)
        return [CampaignPerformance(campaign_id=r["campaign_id"] or "unknown", campaign_name=r["campaign_name"] or "Unknown Campaign", source=r["source"], status="active", spend=r["spend"], revenue=r["revenue"], roas=r["roas"], conversions=r["conversions"], cpa=r["cac"], clicks=r["clicks"], ctr=r["ctr"], cpc=r["cpc"]) for r in rows]

    async def _fetch_metrics_from_db(self, start_date: date, end_date: date) -> list[UnifiedMetric]:
        """
        Memory-efficient database fetch using scalars() and offloaded pivoting.
        """
        stmt = select(MarketingMetric).where(
            MarketingMetric.date >= start_date,
            MarketingMetric.date <= end_date
        )
        res = await self.session.execute(stmt)
        metrics = res.scalars().all()
        if not metrics: return []
        
        def _pivot():
            data = [
                {
                    "source": m.source, "date": m.date, "metric_type": m.metric_type, "value": m.value,
                    "campaign_id": m.dimensions.get("campaign_id"),
                    "campaign_name": m.dimensions.get("campaign_name"),
                    "ad_group_id": m.dimensions.get("ad_group_id"),
                    "ad_group_name": m.dimensions.get("ad_group_name")
                } for m in metrics
            ]
            df = pl.DataFrame(data)
            df = df.with_columns(pl.col("metric_type").replace({"spend": "cost"}))
            wide = df.pivot(values="value", index=["source", "date", "campaign_id", "campaign_name", "ad_group_id", "ad_group_name"], on="metric_type", aggregate_function="sum").fill_null(0.0)
            for col in ["impressions", "clicks", "cost", "conversions", "revenue"]:
                if col not in wide.columns: wide = wide.with_columns(pl.lit(0.0).alias(col))
            return wide.to_dicts()
            
        rows = await asyncio.to_thread(_pivot)
        from app.analytics.cleaning import DataCleaner
        return DataCleaner.remove_duplicates(DataCleaner.clean_metrics([UnifiedMetric(**r) for r in rows]))

    async def upload_excel_report(self, file: UploadFile, clientId: str) -> dict:
        if not file.filename.endswith((".xls", ".xlsx")): raise HTTPException(status_code=400, detail="Invalid file type")
        temp_dir = anyio.Path("/tmp/uploads")
        await temp_dir.mkdir(parents=True, exist_ok=True)
        local_file_path = temp_dir / file.filename
        await local_file_path.write_bytes(await file.read())
        df = await asyncio.to_thread(pd.read_excel, str(local_file_path))
        AnalyticsService._validate_campaign_report(df)
        blob_url = await asyncio.to_thread(upload_file_to_blob, local_file_path=str(local_file_path), clientId=clientId)
        await self.session.execute(insert(ReportUpload).values({"report_type": "campaign_report", "filename": file.filename, "row_data": {"filename": file.filename, "blob_url": blob_url, "campaign_type": "campaign_report", "client_id": clientId, "size": file.size}}))
        await self.session.commit()
        return {"report_type": "campaign_report", "blob_url": blob_url}

    async def upload_facebook_report(self, blob_url: str, report_type: str, clientId: str) -> dict:
        report = ReportUpload(report_type=report_type, filename=report_type, row_data={"filename": report_type, "blob_url": blob_url, "campaign_type": report_type, "client_id": clientId})
        self.session.add(report); await self.session.commit(); await self.session.refresh(report)
        return report

    async def get_reports(self, report_type: str | None = None):
        stmt = select(ReportUpload)
        if report_type: stmt = stmt.where(ReportUpload.report_type == report_type)
        return (await self.session.execute(stmt)).scalars().all()

    async def get_report_rows(self, report_id: int):
        report = (await self.session.execute(select(ReportUpload).where(ReportUpload.id == report_id))).scalar_one_or_none()
        if not report: raise HTTPException(status_code=404, detail="Report not found")
        return report

    async def delete_report(self, report_id: int):
        report = (await self.session.execute(select(ReportUpload).where(ReportUpload.id == report_id))).scalar_one_or_none()
        if not report: raise HTTPException(status_code=404, detail="Report not found")
        file_path = os.path.join("app/uploads", report.filename)
        await asyncio.to_thread(lambda: os.remove(file_path) if os.path.exists(file_path) else None)
        await self.session.execute(delete(ReportUpload).where(ReportUpload.id == report_id)); await self.session.commit()
        return {"message": "Report and file deleted successfully"}

    @staticmethod
    def _validate_campaign_report(df: pd.DataFrame) -> None:
        missing = CAMPAIGN_REPORT_COLUMNS - set(df.columns)
        if missing: raise HTTPException(status_code=400, detail=f"Missing columns: {missing}")

    async def create_analytics_request(self, payload):
        request = AnalyticsRequest(id=uuid.uuid4(), source_type=payload.source_type, source_id=payload.source_id, account_id=payload.account_id, metrics=payload.metrics, filters=payload.filters.model_dump(mode="json") if payload.filters else None, status="PENDING")
        self.session.add(request); await self.session.commit()
        return request.id

    async def get_analytics_result(self, request_id: UUID):
        request = await self.session.get(AnalyticsRequest, request_id)
        if not request: return {"status": "NOT_FOUND", "source": "", "filters": {}, "metrics": [], "graphs": []}
        m_task = self.session.execute(select(AnalyticsResult).where(AnalyticsResult.analytics_request_id == request_id))
        g_task = self.session.execute(select(AnalyticsGraph).where(AnalyticsGraph.analytics_request_id == request_id))
        m_res, g_res = await asyncio.gather(m_task, g_task)
        return {"status": request.status or "PENDING", "filters": getattr(request, "filters", {}) or {}, "source": request.source_type or "", "metrics": [{"name": r.metric_name, "value": r.metric_value} for r in m_res.scalars().all()], "graphs": [{"type": g.graph_type, "metric": g.metric_name, "data": g.graph_data} for g in g_res.scalars().all()]}
    
    async def store_results(self, request_id: UUID, results: dict[str, float]):
        self.session.add_all([AnalyticsResult(id=uuid.uuid4(), analytics_request_id=request_id, metric_name=metric, metric_value=value) for metric, value in results.items()]); await self.session.commit()

    async def update_status(self, request: AnalyticsRequest, status: str):
        request.status = status
        if status == "COMPLETED": request.completed_at = datetime.utcnow()
        self.session.add(request); await self.session.commit()

    async def fail_request(self, request_id: UUID, error: str):
        request = await self.session.get(AnalyticsRequest, request_id)
        request.status = "FAILED"; request.error_message = error
        self.session.add(request); await self.session.commit()

    async def get_blob_url_from_db(self, file_id: int) -> str:
        row_data = (await self.session.execute(select(ReportUpload.row_data).where(ReportUpload.id == file_id))).scalar_one_or_none()
        if not row_data: raise ValueError("File not found")
        return row_data["blob_url"]
    
    async def get_request(self, request_id: uuid.UUID):
        request = (await self.session.execute(select(AnalyticsRequest).where(AnalyticsRequest.id == request_id))).scalar_one_or_none()
        if not request: raise HTTPException(status_code=404, detail=f"Analytics request {request_id} not found")
        return request
    
    def apply_filters(self, df: pd.DataFrame, filters: dict | None) -> pd.DataFrame:
        if not filters: return df
        if filters.get("start_date") and "Date" in df.columns: df = df[df["Date"] >= filters["start_date"]]
        if filters.get("end_date") and "Date" in df.columns: df = df[df["Date"] <= filters["end_date"]]
        if filters.get("campaign_type") and "Campaign type" in df.columns: df = df[df["Campaign type"] == filters["campaign_type"]]
        return df

    def compute_metrics(self, df: pd.DataFrame, metrics: list[str]) -> dict[str, float]:
        results = {}
        for m in metrics:
            if (cfg := METRIC_REGISTRY.get(m)) and (req := cfg.get("requires")) and all(c in df.columns for c in req):
                results[m] = cfg["func"](**{c: df[c].sum() for c in req})
        return results
    
    async def store_graphs(self, request_id, graphs: list[dict]):
        self.session.add_all([AnalyticsGraph(id=uuid.uuid4(), analytics_request_id=request_id, graph_type=g["type"], metric_name=g["metric"], graph_data=g) for g in graphs]); await self.session.commit()

    async def generate_graphs_async(self, df, metrics):
        def _generate():
            graphs = []
            for m in metrics:
                if m in df.columns:
                    vals = df[m].dropna().astype(float)
                    counts, bin_edges = np.histogram(vals, bins=10)
                    graphs.append({"type": "histogram", "metric": m, "bins": bin_edges[:-1].tolist(), "counts": counts.tolist()})
                    if "date" in df.columns:
                        df_dt = df.copy(); df_dt["date"] = pd.to_datetime(df_dt["date"])
                        grp = df_dt.groupby("date")[m].sum().reset_index().sort_values("date")
                        graphs.append({"type": "line", "metric": m, "x": grp["date"].dt.strftime("%Y-%m-%d").tolist(), "y": grp[m].tolist()})
            return graphs
        return await asyncio.to_thread(_generate)

    async def process_and_store_campaigns(self, df: pl.DataFrame, request):
        if df is None or len(df) == 0 or "campaign_id" not in df.columns: return
        if not isinstance(df, pl.DataFrame): df = pl.from_pandas(df)
        def _prepare():
            recs = []
            for cid in df.select("campaign_id").unique().to_series().to_list():
                cdf = df.filter(pl.col("campaign_id") == cid)
                v_metrics = AnalyticsService.filter_valid_metrics(df, request.metrics)
                res = self.compute_metrics(cdf.to_pandas(), v_metrics) if v_metrics else {}
                path = AnalyticsService._save_campaign_df_to_excel_sync(cdf, f"{request.source_type}{cid}")
                url = upload_file_to_blob(local_file_path=path, clientId=request.account_id)
                cols = ["date", "impressions", "clicks", "cost", "conversions", "conversions_value", "reach", "cpc", "ctr", "cpm"]
                recs.append({"id": uuid.uuid4(), "analytics_request_id": request.id, "client_id": request.account_id, "campaign_id": str(cid), "campaign_name": (cdf["campaign_name"].drop_nulls().unique().to_list() or [None])[0], "source_type": request.source_type, "metrics": {**MetricsCalculator.calculate_summary_metrics(cdf), **res}, "graphs": AnalyticsService._generate_campaign_graphs_sync(cdf), "filters": request.filters or {}, "file_info": {"filename": path, "blob_url": url, "row_count": len(cdf)}, "raw_data": cdf.select([c for c in cols if c in cdf.columns]).to_dicts() if any(c in cdf.columns for c in cols) else []})
            return recs
        data = await asyncio.to_thread(_prepare)
        if data: self.session.add_all([CampaignAnalytics(**d) for d in data]); await self.session.commit()

    async def get_filters(self, client_id: str):
        res = await self.session.execute(select(AnalyticsRequest.filters).where(AnalyticsRequest.account_id == client_id).order_by(AnalyticsRequest.created_at.desc()))
        return [row.filters for row in res.all()]

    async def get_campaign(self, client_id: str, campaign_id: str, start_date: str, end_date: str):
        campaign = (await self.session.execute(select(CampaignAnalytics).where(CampaignAnalytics.client_id == client_id, CampaignAnalytics.campaign_id == campaign_id, CampaignAnalytics.filters["start_date"].astext == start_date, CampaignAnalytics.filters["end_date"].astext == end_date))).scalar_one_or_none()
        if not campaign: raise HTTPException(status_code=404, detail="No Data Found")
        return campaign
    
    async def calculate_data_more_than_one_day(self, client_id: str, campaign_id: str, start_dt: date, end_dt: date):
        campaigns = (await self.session.execute(select(CampaignAnalytics).where(CampaignAnalytics.client_id == client_id, CampaignAnalytics.campaign_id == campaign_id, cast(CampaignAnalytics.filters["start_date"].astext, Date) >= start_dt, cast(CampaignAnalytics.filters["end_date"].astext, Date) <= end_dt))).scalars().all()
        if not campaigns: return {}
        def _process():
            raw = []
            for c in campaigns:
                if c.raw_data: raw.extend(c.raw_data if isinstance(c.raw_data, list) else [c.raw_data])
            if not raw: return None
            df = pd.DataFrame(raw); metrics = ['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov']
            v_metrics = AnalyticsService.filter_valid_metrics(df, metrics); res = self.compute_metrics(df, v_metrics) if v_metrics else {}
            graphs = []
            for m in v_metrics:
                if m in df.columns:
                    v = df[m].dropna().astype(float); counts, edges = np.histogram(v, bins=10)
                    graphs.append({"type": "histogram", "metric": m, "bins": edges[:-1].tolist(), "counts": counts.tolist()})
                    if "date" in df.columns:
                        dt = df.copy(); dt["date"] = pd.to_datetime(dt["date"])
                        g = dt.groupby("date")[m].sum().reset_index().sort_values("date")
                        graphs.append({"type": "line", "metric": m, "x": g["date"].dt.strftime("%Y-%m-%d").tolist(), "y": g[m].tolist()})
            return {"client_id": client_id, "campaign_id": campaign_id, "campaign_name": campaigns[0].campaign_name, "source_type": campaigns[0].source_type, "metrics": {**MetricsCalculator.calculate_summary_metrics(pl.from_pandas(df)), **res}, "graphs": graphs, "filters": {"start_date": start_dt, "end_date": end_dt}}
        return (await asyncio.to_thread(_process)) or {}

    async def get_dashboard(self, client_id: str, source_type: Optional[str] = None, start_date: Optional[str] = None, end_date: Optional[str] = None):
        try:
            stmt = select(AnalyticsRequest).where(AnalyticsRequest.account_id == client_id)
            if source_type: stmt = stmt.where(AnalyticsRequest.source_type == source_type)
            if start_date and end_date: stmt = stmt.where(AnalyticsRequest.filters.op("->>")("start_date") == start_date, AnalyticsRequest.filters.op("->>")("end_date") == end_date)
            req = (await self.session.execute(stmt.order_by(AnalyticsRequest.created_at.desc()))).scalars().first()
            if not req: req = (await self.session.execute(select(AnalyticsRequest).where(AnalyticsRequest.account_id == client_id).order_by(AnalyticsRequest.created_at.desc()))).scalars().first()
            if not req: raise HTTPException(status_code=404, detail="No dashboard data found")
            m_res, g_res = await asyncio.gather(self.session.execute(select(AnalyticsResult).where(AnalyticsResult.analytics_request_id == req.id)), self.session.execute(select(AnalyticsGraph).where(AnalyticsGraph.analytics_request_id == req.id)))
            return {"id": req.id, "client_id": req.account_id, "source_type": req.source_type, "filters": req.filters, "metrics": [{"metric_name": m.metric_name, "metric_value": m.metric_value, "computed_at": m.computed_at} for m in m_res.scalars().all()], "graphs": [{"graph_type": g.graph_type, "metric_name": g.metric_name, "graph_data": g.graph_data, "created_at": g.created_at} for g in g_res.scalars().all()]}
        except SQLAlchemyError as e: raise HTTPException(status_code=500, detail=str(e))

    @staticmethod
    def _save_campaign_df_to_excel_sync(df, source_type: str) -> str:
        temp_dir = f"/tmp/{source_type}"; os.makedirs(temp_dir, exist_ok=True); path = f"{temp_dir}.xlsx"
        (df.to_pandas() if isinstance(df, pl.DataFrame) else df).to_excel(path, index=False); return path

    @staticmethod
    def _generate_campaign_graphs_sync(df: pl.DataFrame):
        graphs = []
        for col in [c for c in df.columns if df[c].dtype in [pl.Float64, pl.Int64]]:
            vals = df[col].drop_nulls().to_list()
            if vals:
                counts, bins = np.histogram(vals, bins=10); graphs.append({"type": "histogram", "metric": col, "bins": bins[:-1].tolist(), "counts": counts.tolist()})
            if "date" in df.columns:
                g = df.group_by("date").agg(pl.col(col).sum()).sort("date"); graphs.append({"type": "line", "metric": col, "x": g["date"].cast(pl.Utf8).to_list(), "y": g[col].to_list()})
        return graphs

    async def get_campaign_list(self, client_id: str, source_type: Optional[str] = None):
        stmt = select(CampaignAnalytics.campaign_id, CampaignAnalytics.campaign_name, CampaignAnalytics.filters, CampaignAnalytics.source_type).where(CampaignAnalytics.client_id == client_id)
        if source_type: stmt = stmt.where(CampaignAnalytics.source_type == source_type)
        return [{"campaign_id": r.campaign_id, "campaign_name": r.campaign_name, "source_type": r.source_type, "filters": r.filters} for r in (await self.session.execute(stmt)).all()]
    
    @staticmethod
    def filter_valid_metrics(df, requested_metrics: list[str]) -> list[str]:
        avail = set(df.columns)
        return [m for m in requested_metrics if (cfg := METRIC_REGISTRY.get(m)) and set(cfg["requires"]).issubset(avail)]
