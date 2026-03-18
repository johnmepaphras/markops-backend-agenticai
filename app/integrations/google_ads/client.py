"""Google Ads API client."""

from datetime import datetime, timedelta
from typing import Any

from google.ads.googleads.client import GoogleAdsClient as GoogleAdsAPIClient
from google.ads.googleads.errors import GoogleAdsException

from app.config import get_settings
from app.integrations.base import BaseIntegration
from app.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()

MICROS_DIVISOR = 1_000_000

def micros_to_currency(value: int | None) -> float:
    if not value:
        return 0.0
    return round(value / MICROS_DIVISOR, 6)

from app.integrations.base import BaseIntegration, MarketingIntegrationStrategy

class GoogleAdsClient(BaseIntegration, MarketingIntegrationStrategy):
    """Client for Google Ads API integration."""

    def __init__(self, credentials: dict, customer_id: str = None):
        """Initialize Google Ads client."""
        super().__init__()
        self.client = None
        self.credentials = credentials
        self.customer_id = customer_id or credentials.get("GOOGLE_ADS_CUSTOMER_ID")

    def get_platform_name(self) -> str:
        return "google_ads"

    def validate_credentials(self) -> tuple[bool, str]:
        required_keys = [
            "GOOGLE_ADS_CUSTOMER_ID",
            "GOOGLE_ADS_DEVELOPER_TOKEN",
            "GOOGLE_ADS_CLIENT_ID",
            "GOOGLE_ADS_CLIENT_SECRET",
            "GOOGLE_ADS_REFRESH_TOKEN",
        ]
        missing = [k for k in required_keys if k not in self.credentials]
        if missing:
            return False, f"Missing keys: {', '.join(missing)}"
        return True, ""

    async def fetch_historical_data(self, start_date: str, end_date: str) -> Any:
        """Standardized historical data fetch for Google Ads."""
        return await self.get_performance_metrics(date_from=start_date, date_to=end_date)

    async def authenticate(self) -> bool:
        """
        Initialize Google Ads API client.
        
        Returns:
            True if authentication successful
        """
        try:
            credentials = {
                "developer_token": self.credentials["GOOGLE_ADS_DEVELOPER_TOKEN"],
                "client_id": self.credentials["GOOGLE_ADS_CLIENT_ID"],
                "client_secret": self.credentials["GOOGLE_ADS_CLIENT_SECRET"],
                "refresh_token": self.credentials["GOOGLE_ADS_REFRESH_TOKEN"],
                "use_proto_plus": True,
            }
            
            self.client = GoogleAdsAPIClient.load_from_dict(credentials)
            logger.info("google_ads_authentication_successful")
            return True
        except Exception as e:
            logger.error("google_ads_authentication_failed", error=str(e))
            return False

    async def fetch_data(self, **kwargs) -> dict[str, Any]:
        """
        Fetch data from Google Ads API.
        
        Args:
            **kwargs: Google Ads-specific parameters
            
        Returns:
            Fetched data
        """
        data_type = kwargs.get("type", "campaigns")
        
        if data_type == "campaigns":
            return await self.get_campaigns()
        elif data_type == "ad_groups":
            return await self.get_ad_groups()
        elif data_type == "keywords":
            return await self.get_keywords()
        elif data_type == "performance":
            return await self.get_performance_metrics(**kwargs)
        else:
            raise ValueError(f"Unknown data type: {data_type}")

    async def get_campaigns(self) -> list[dict[str, Any]]:
        """
        Get all campaigns.
        
        Returns:
            List of campaigns
        """
        if not self.client:
            await self.authenticate()

        ga_service = self.client.get_service("GoogleAdsService")

        query = """
            SELECT
                campaign.id,
                campaign.name,
                campaign.status,
                campaign.advertising_channel_type,
                campaign.start_date,
                campaign.end_date
            FROM campaign
            ORDER BY campaign.id
        """

        try:
            response = ga_service.search(customer_id=self.customer_id, query=query)
            campaigns = []
            
            for row in response:
                campaigns.append({
                    "id": row.campaign.id,
                    "name": row.campaign.name,
                    "status": row.campaign.status.name,
                    "channel_type": row.campaign.advertising_channel_type.name,
                    "start_date": row.campaign.start_date,
                    "end_date": row.campaign.end_date,
                })
            
            return campaigns
        except GoogleAdsException as e:
            logger.error("google_ads_query_failed", error=str(e))
            raise

    async def get_ad_groups(self) -> list[dict[str, Any]]:
        """
        Get all ad groups.
        
        Returns:
            List of ad groups
        """
        if not self.client:
            await self.authenticate()

        ga_service = self.client.get_service("GoogleAdsService")

        query = """
            SELECT
                ad_group.id,
                ad_group.name,
                ad_group.status,
                ad_group.campaign,
                ad_group.cpc_bid_micros
            FROM ad_group
            ORDER BY ad_group.id
        """

        try:
            response = ga_service.search(customer_id=self.customer_id, query=query)
            ad_groups = []
            
            for row in response:
                ad_groups.append({
                    "id": row.ad_group.id,
                    "name": row.ad_group.name,
                    "status": row.ad_group.status.name,
                    "campaign": row.ad_group.campaign,
                    "cpc_bid_micros": row.ad_group.cpc_bid_micros,
                })
            
            return ad_groups
        except GoogleAdsException as e:
            logger.error("google_ads_query_failed", error=str(e))
            raise

    async def get_keywords(self) -> list[dict[str, Any]]:
        """
        Get all keywords.
        
        Returns:
            List of keywords
        """
        if not self.client:
            await self.authenticate()

        ga_service = self.client.get_service("GoogleAdsService")

        query = """
            SELECT
                ad_group_criterion.keyword.text,
                ad_group_criterion.keyword.match_type,
                ad_group_criterion.status,
                ad_group_criterion.ad_group,
                ad_group_criterion.cpc_bid_micros
            FROM keyword_view
            WHERE ad_group_criterion.type = KEYWORD
        """

        try:
            response = ga_service.search(customer_id=self.customer_id, query=query)
            keywords = []
            
            for row in response:
                keywords.append({
                    "text": row.ad_group_criterion.keyword.text,
                    "match_type": row.ad_group_criterion.keyword.match_type.name,
                    "status": row.ad_group_criterion.status.name,
                    "ad_group": row.ad_group_criterion.ad_group,
                    "cpc_bid_micros": row.ad_group_criterion.cpc_bid_micros,
                })
            
            return keywords
        except GoogleAdsException as e:
            logger.error("google_ads_query_failed", error=str(e))
            raise

    async def get_performance_metrics(
        self, date_from: str | None = None, date_to: str | None = None
    ) -> list[dict[str, Any]]:
        """
        Get performance metrics.
        
        Args:
            date_from: Start date (YYYY-MM-DD)
            date_to: End date (YYYY-MM-DD)
            
        Returns:
            List of performance metrics
        """
        if not self.client:
            await self.authenticate()

        # Default to last 30 days
        if not date_from:
            date_from = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        if not date_to:
            date_to = datetime.now().strftime("%Y-%m-%d")

        ga_service = self.client.get_service("GoogleAdsService")

        query = f"""
            SELECT
                customer.currency_code,
                campaign.id,
                campaign.name,
                campaign.status,
                metrics.impressions,
                metrics.clicks,
                metrics.cost_micros,
                metrics.conversions,
                metrics.conversions_value,
                metrics.average_cpc,
                metrics.ctr,
                segments.date
            FROM campaign
            WHERE segments.date BETWEEN '{date_from}' AND '{date_to}'
            ORDER BY segments.date DESC
        """

        try:
            response = ga_service.search(customer_id=self.customer_id, query=query)
            metrics = []
            
            for row in response:
                currency = row.customer.currency_code

                cost = micros_to_currency(row.metrics.cost_micros)
                cpc = micros_to_currency(row.metrics.average_cpc)
                metrics.append({
                    "currency": currency,
                    "campaign_id": row.campaign.id,
                    "campaign_name": row.campaign.name,
                    "campaign_status": row.campaign.status.name,
                    "date": row.segments.date,
                    "impressions": row.metrics.impressions,
                    "clicks": row.metrics.clicks,
                    "cost": cost,
                    "conversions": row.metrics.conversions,
                    "conversions_value": row.metrics.conversions_value,
                    "cpc": cpc,
                    "ctr": row.metrics.ctr,
                })
            
            return metrics
        except GoogleAdsException as e:
            logger.error("google_ads_query_failed", error=str(e))
            raise

    async def sync(self, **kwargs) -> None:
        """
        Sync Google Ads data to database.
        
        Args:
            **kwargs: Sync parameters (date_from, date_to)
            
        Raises:
            AuthenticationError: If authentication fails
        """
        logger.info("google_ads_sync_started", customer_id=self.customer_id)

        try:
            # Authenticate and check result
            authenticated = await self.authenticate()
            if not authenticated:
                raise GoogleAdsException("Authentication failed: Invalid credentials or configuration")

            # Fetch campaigns
            campaigns = await self.get_campaigns()
            
            # Fetch ad groups
            ad_groups = await self.get_ad_groups()
            
            # Fetch keywords
            keywords = await self.get_keywords()
            
            # Fetch performance metrics
            metrics = await self.get_performance_metrics(
                date_from=kwargs.get("date_from"),
                date_to=kwargs.get("date_to"),
            )

            # TODO: Store data in database
            logger.info(
                "google_ads_sync_completed",
                customer_id=self.customer_id,
                campaigns_count=len(campaigns),
                ad_groups_count=len(ad_groups),
                keywords_count=len(keywords),
                metrics_count=len(metrics),
            )
            return metrics

        except Exception as e:
            logger.error("google_ads_sync_failed", customer_id=self.customer_id, error=str(e))
            raise
