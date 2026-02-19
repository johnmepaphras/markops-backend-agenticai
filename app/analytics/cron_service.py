import os
import logging
from datetime import datetime, timedelta
import uuid
import pandas as pd
import pytz
from sqlalchemy import UUID

from app.analytics.metric_registry import METRIC_REGISTRY
from app.analytics.processors.metrics import MetricsCalculator
from app.analytics.schemas import AnalyticsComputeRequest
from app.analytics.service import AnalyticsService
from app.config import get_settings
from app.database import AsyncSessionLocal
from app.integrations.facebook_ads.client import FacebookAdsClient
from app.integrations.google_ads.client import GoogleAdsClient
from app.tasks.analytics_source import FileAnalyticsSource
from app.analytics.excel_utils import normalize_columns
from app.utils.blob_storage import upload_file_to_blob

logger = logging.getLogger(__name__)
settings = get_settings()

IST = pytz.timezone("Asia/Kolkata")

def get_yesterday_dates():
    now = datetime.now(IST)
    yesterday = now.date() - timedelta(days=1)

    return yesterday.isoformat(), yesterday.isoformat()

async def fetch_google_analytics_data():
    try:
        print("Running GA fetch at:", datetime.utcnow())
        start_date, end_date = get_yesterday_dates()
        #we need to loop through profiles based on the credentials and account_id will be dynamic
        payload = AnalyticsComputeRequest(
            source_type ="google_analytics",
            metrics = ['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov'],
            account_id = "acdfb25c-e2cf-481c-9cb8-cc54f124afe8",
            filters = {
                "start_date": start_date,
                "end_date": end_date,
            }
        )
        await run_analytics(payload)
        logger.info("Google Analytics data fetched successfully")

    except Exception as e:
        logger.error(f"Error in GA cron job: {str(e)}")

async def fetch_facebook_analytics_data():
    try:
        print("Running FA fetch at:", datetime.utcnow())
        start_date, end_date = get_yesterday_dates()
        #we need to loop through profiles based on the credentials and account_id will be dynamic
        payload = AnalyticsComputeRequest(
            source_type ="facebook_ads",
            metrics = ['ctr', 'cpc', 'roas', 'conversion_rate', 'cac', 'cpm', 'aov'],
            account_id = "acdfb25c-e2cf-481c-9cb8-cc54f124afe8",
            filters = {
                "start_date": start_date,
                "end_date": end_date,
            }
        )
        await run_analytics(payload)
        logger.info("Facebook Analytics data fetched successfully")

    except Exception as e:
        logger.error(f"Error in FA cron job: {str(e)}")

def filter_valid_metrics(df, requested_metrics: list[str]) -> list[str]:
    valid_metrics = []
    available_columns = set(df.columns)

    for metric in requested_metrics:
        metric_config = METRIC_REGISTRY.get(metric)

        if not metric_config:
            print(f"Metric '{metric}' not registered. Skipping.")
            continue

        required_columns = set(metric_config["requires"])

        if required_columns.issubset(available_columns):
            valid_metrics.append(metric)
        else:
            missing = required_columns - available_columns
            print(
                f"Skipping metric '{metric}' — missing columns: {missing}"
            )

    return valid_metrics

async def run_analytics(payload: AnalyticsComputeRequest):
    async with AsyncSessionLocal() as session:
        service = AnalyticsService(session)
        request_id = await service.create_analytics_request(payload)
        request = await service.get_request(request_id)
        print(3)
        await service.update_status(request, "RUNNING")
        print(4)
        try:
            df = await resolve_source(request)
            print(5)
            df = normalize_columns(df)
            print('after normalize column')
            print(6)
            df = service.apply_filters(df, request.filters)
            valid_metrics = filter_valid_metrics(df, request.metrics)
            if not valid_metrics:
                print("No valid metrics to compute.")
                return {}
            print(valid_metrics)
            results = service.compute_metrics(df, valid_metrics)
            print('results')
            graphs = service.generate_graphs(df, valid_metrics)
            print('graphs')
            summary_metrics = MetricsCalculator.calculate_summary_metrics(df)
            print('summary_metrics')

            await service.store_results(request.id, results)
            print('stored results')
            await service.store_graphs(request.id, graphs)
            print('stored graphs')
            await service.store_results(request.id, summary_metrics)
            print('stored summary_metrics')
            print('Campaign Level Data Analytics')
            await service.process_and_store_campaigns(df, request)
            await service.update_status(request, "COMPLETED")

        except Exception as e:
            await service.fail_request(request.id, str(e))

async def resolve_source(request):
    async with AsyncSessionLocal() as session:
        service = AnalyticsService(session)
        print(4)
        print(request.source_type)
        print(request.source_id)
        if request.source_type == "file":
            blob_url = await service.get_blob_url_from_db(request.source_id)
            print(blob_url)
            source = FileAnalyticsSource(blob_url)
            return await source.load_dataframe()

        if request.source_type == "google_analytics":
            print(5)
            print('getting google data')
            df = await fetch_google_ads_dataframe(
                start_date=request.filters["start_date"],
                end_date=request.filters["end_date"],
            )
            print('got google data')
            local_path = save_df_to_excel(df, 'google_analytics')
            print('upload file to blob')
            blob_url = upload_file_to_blob(
                local_file_path=local_path,
                clientId=request.account_id,
            )
            print('uploaded file to blob')
            report = await service.upload_facebook_report(
                blob_url=blob_url,
                report_type="google_analytics",
                clientId=request.account_id,
            )
            print('uploaded data to db')
            request.source_id = report.id
            await session.commit()
            print('attached id to db')
            return df

        if request.source_type == "facebook_ads":
            print(5)
            print('getting facebook data')
            df = await fetch_facebook_ads_dataframe(
                start_date=request.filters["start_date"],
                end_date=request.filters["end_date"],
            )
            print('got fb data')
            print(df)
            local_path = save_df_to_excel(df, 'facebook_ads')
            print('upload file to blob')
            blob_url = upload_file_to_blob(
                local_file_path=local_path,
                clientId=request.account_id,
            )
            print('uploaded file to blob')
            report = await service.upload_facebook_report(
                blob_url=blob_url,
                report_type="facebook_ads",
                clientId=request.account_id,
            )
            print('uploaded data to db')
            request.source_id = report.id
            await session.commit()
            print('attached id to db')
            return df

        raise ValueError("Unsupported source type")

async def fetch_facebook_ads_dataframe(
    start_date: str,
    end_date: str,
) -> pd.DataFrame:

    print('sent request to facebook')
    print(start_date)
    print(end_date)
    async with FacebookAdsClient() as client:
        rows = await client.fetch_insights_df(
            account_id=settings.facebook_app_id,
            date_from=start_date,
            date_to=end_date,
        )

    return pd.DataFrame(rows)

async def fetch_google_ads_dataframe(
    start_date: str,
    end_date: str,
) -> pd.DataFrame:

    print('sent request to google')
    async with GoogleAdsClient() as client:
        rows = await client.sync(date_from=start_date, date_to=end_date)

    return pd.DataFrame(rows)

def save_df_to_excel(df: pd.DataFrame, source_type: str) -> str:
    temp_dir = f"/tmp/{source_type}"
    os.makedirs(temp_dir, exist_ok=True)

    path = f"{temp_dir}.xlsx"
    df.to_excel(path, index=False)

    return path
