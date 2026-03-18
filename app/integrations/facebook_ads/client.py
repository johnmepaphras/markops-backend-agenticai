"""Facebook Ads API client."""

from datetime import datetime, timedelta
from typing import Any
import pandas as pd
from facebook_business.adobjects.adaccount import AdAccount
from facebook_business.adobjects.campaign import Campaign
from facebook_business.adobjects.adset import AdSet
from facebook_business.adobjects.ad import Ad
from facebook_business.adobjects.adsinsights import AdsInsights
from facebook_business.api import FacebookAdsApi

from app.config import get_settings
from app.integrations.base import BaseIntegration
from app.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()


from app.integrations.base import BaseIntegration, MarketingIntegrationStrategy

class FacebookAdsClient(BaseIntegration, MarketingIntegrationStrategy):
    """Client for Facebook Ads API integration."""

    def __init__(self, credentials: dict):
        """Initialize Facebook Ads client."""
        super().__init__(
            api_key=credentials.get("FACEBOOK_ACCESS_TOKEN"),
        )
        self.credentials = credentials
        self.app_id = credentials.get("FACEBOOK_APP_ID")
        self.app_secret = credentials.get("FACEBOOK_APP_SECRET")
        self.api: FacebookAdsApi | None = None

    def get_platform_name(self) -> str:
        return "facebook_ads"

    def validate_credentials(self) -> tuple[bool, str]:
        required_keys = [
            "FACEBOOK_APP_ID",
            "FACEBOOK_APP_SECRET",
            "FACEBOOK_ACCESS_TOKEN",
        ]
        missing = [k for k in required_keys if k not in self.credentials]
        if missing:
            return False, f"Missing keys: {', '.join(missing)}"
        return True, ""

    async def fetch_historical_data(self, start_date: str, end_date: str) -> Any:
        """Standardized historical data fetch for Facebook Ads."""
        account_id = self.credentials.get("FACEBOOK_APP_ID")
        if not account_id:
             raise ValueError("FACEBOOK_APP_ID missing from credentials")
        return await self.get_insights(
            account=AdAccount(f"act_{account_id}"),
            date_from=start_date,
            date_to=end_date
        )

    async def authenticate(self) -> bool:
        """
        Initialize Facebook Ads API.
        
        Returns:
            True if authentication successful
        """
        try:
            FacebookAdsApi.init(
                app_id=self.app_id,
                app_secret=self.app_secret,
                access_token=self.api_key,
            )
            self.api = FacebookAdsApi.get_default_api()
            logger.info("facebook_ads_authentication_successful")
            return True
        except Exception as e:
            logger.error("facebook_ads_authentication_failed", error=str(e))
            return False

    async def fetch_data(self, **kwargs) -> dict[str, Any]:
        """
        Fetch data from Facebook Ads API.
        
        Args:
            **kwargs: Facebook Ads-specific parameters
            
        Returns:
            Fetched data
        """
        account_id = kwargs.get("account_id")
        data_type = kwargs.get("type", "campaigns")
        
        if not account_id:
            raise ValueError("account_id is required")

        account = AdAccount(f"act_{account_id}")
        
        if data_type == "campaigns":
            return await self.get_campaigns(account)
        elif data_type == "adsets":
            return await self.get_adsets(account)
        elif data_type == "ads":
            return await self.get_ads(account)
        elif data_type == "insights":
            return await self.get_insights(account, **kwargs)
        else:
            raise ValueError(f"Unknown data type: {data_type}")

    async def get_campaigns(self, account: AdAccount) -> list[dict[str, Any]]:
        """
        Get all campaigns for an account.
        
        Args:
            account: Facebook Ad Account
            
        Returns:
            List of campaigns
        """
        campaigns = account.get_campaigns(
            fields=[
                Campaign.Field.id,
                Campaign.Field.name,
                Campaign.Field.status,
                Campaign.Field.objective,
                Campaign.Field.created_time,
                Campaign.Field.updated_time,
            ]
        )
        
        return [dict(campaign) for campaign in campaigns]

    async def get_adsets(self, account: AdAccount) -> list[dict[str, Any]]:
        """
        Get all ad sets for an account.
        
        Args:
            account: Facebook Ad Account
            
        Returns:
            List of ad sets
        """
        adsets = account.get_ad_sets(
            fields=[
                AdSet.Field.id,
                AdSet.Field.name,
                AdSet.Field.status,
                AdSet.Field.campaign_id,
                AdSet.Field.daily_budget,
                AdSet.Field.lifetime_budget,
                AdSet.Field.created_time,
                AdSet.Field.updated_time,
            ]
        )
        
        return [dict(adset) for adset in adsets]

    async def get_ads(self, account: AdAccount) -> list[dict[str, Any]]:
        """
        Get all ads for an account.
        
        Args:
            account: Facebook Ad Account
            
        Returns:
            List of ads
        """
        ads = account.get_ads(
            fields=[
                Ad.Field.id,
                Ad.Field.name,
                Ad.Field.status,
                Ad.Field.adset_id,
                Ad.Field.campaign_id,
                Ad.Field.created_time,
                Ad.Field.updated_time,
            ]
        )
        
        return [dict(ad) for ad in ads]

    async def get_account_currency(self, account: AdAccount) -> str:
        account_data = account.api_get(fields=["currency"])
        return account_data.get("currency", "USD")

    async def get_insights(
        self,
        account: AdAccount,
        date_from: str | None = None,
        date_to: str | None = None,
        level: str = "campaign",
    ) -> list[dict[str, Any]]:
        """
        Get insights/metrics for an account.
        
        Args:
            account: Facebook Ad Account
            date_from: Start date (YYYY-MM-DD)
            date_to: End date (YYYY-MM-DD)
            level: Aggregation level (account, campaign, adset, ad)
            
        Returns:
            List of insights
        """
        # Default to last 30 days
        if not date_from:
            date_from = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        if not date_to:
            date_to = datetime.now().strftime("%Y-%m-%d")

        params = {
            "time_range": {"since": date_from, "until": date_to},
            "level": level,
            "time_increment": 1,
        }

        insights = account.get_insights(
            fields=[
                "date_start",
                AdsInsights.Field.campaign_id,
                AdsInsights.Field.campaign_name,
                AdsInsights.Field.impressions,
                AdsInsights.Field.clicks,
                AdsInsights.Field.spend,
                AdsInsights.Field.reach,
                AdsInsights.Field.frequency,
                AdsInsights.Field.cpc,
                AdsInsights.Field.cpm,
                AdsInsights.Field.ctr,
                AdsInsights.Field.conversions,
                AdsInsights.Field.cost_per_conversion,
            ],
            params=params,
        )

        metrics = []

        for row in insights:
            metrics.append({
                "date": row.get("date_start"),
                "campaign_id": row.get("campaign_id"),
                "campaign_name": row.get("campaign_name"),
                "campaign_status": row.get("campaign_status") or row.get("effective_status"),
                "impressions": FacebookAdsClient.to_int(row.get("impressions")),
                "clicks": FacebookAdsClient.to_int(row.get("clicks")),
                "cost": FacebookAdsClient.to_float(row.get("spend")),
                "reach": FacebookAdsClient.to_int(row.get("reach")),
                "conversions": FacebookAdsClient.to_int(row.get("conversions")),
                "ctr": FacebookAdsClient.to_float(row.get("ctr")),
                "cpc": FacebookAdsClient.to_float(row.get("cpc")),
                "cpm": FacebookAdsClient.to_float(row.get("cpm")),
            })

        return metrics
        
        # return [dict(insight) for insight in insights]

    async def sync(self, **kwargs) -> None:
        """
        Sync Facebook Ads data to database.
        
        Args:
            **kwargs: Sync parameters (account_id, date_from, date_to)
            
        Raises:
            ValueError: If authentication fails or account_id is missing
        """
        account_id = kwargs.get("account_id")
        if not account_id:
            raise ValueError("account_id is required for Facebook Ads sync")

        logger.info("facebook_ads_sync_started", account_id=account_id)

        try:
            # Authenticate and check result
            authenticated = await self.authenticate()
            if not authenticated:
                raise ValueError("Facebook Ads authentication failed: Invalid credentials or configuration")
            
            account = AdAccount(f"act_{account_id}")

            # Fetch campaigns
            campaigns = await self.get_campaigns(account)
            
            # Fetch ad sets
            adsets = await self.get_adsets(account)
            
            # Fetch ads
            ads = await self.get_ads(account)
            
            # Fetch insights
            insights = await self.get_insights(
                account,
                date_from=kwargs.get("date_from"),
                date_to=kwargs.get("date_to"),
            )

            # TODO: Store data in database
            logger.info(
                "facebook_ads_sync_completed",
                account_id=account_id,
                campaigns_count=len(campaigns),
                adsets_count=len(adsets),
                ads_count=len(ads),
                insights_count=len(insights),
            )
            return insights

        except Exception as e:
            logger.error("facebook_ads_sync_failed", account_id=account_id, error=str(e))
            raise

    async def fetch_insights_df(
    self,
    account_id: str,
    date_from: str,
    date_to: str,
    level: str = "campaign",
    ) -> pd.DataFrame:
        """
        Fetch insights as a DataFrame with proper error handling.
        
        Args:
            account_id: Facebook Ad Account ID
            date_from: Start date (YYYY-MM-DD)
            date_to: End date (YYYY-MM-DD)
            level: Aggregation level (campaign, adset, ad, account)
            
        Returns:
            DataFrame with insights data
        """
        try:
            authenticated = await self.authenticate()
            if not authenticated:
                logger.error(f"Facebook Ads authentication failed for account {account_id}")
                return pd.DataFrame()

            account = AdAccount(f"act_{account_id}")

            currency = await self.get_account_currency(account)

            logger.info(f"Fetching Facebook Ads insights from {date_from} to {date_to} for account {account_id}")
            
            insights = await self.get_insights(
                account=account,
                date_from=date_from,
                date_to=date_to,
                level=level,
            )

            if not insights:
                logger.warning(f"No insights data returned for account {account_id} from {date_from} to {date_to}")
                return pd.DataFrame()

            logger.info(f"Retrieved {len(insights)} insight records for account {account_id}")

            for row in insights:
                row["currency"] = currency

            df = pd.DataFrame(insights)

            # Normalize column names early
            df.columns = [c.lower() for c in df.columns]

            return df
            
        except Exception as e:
            logger.error(f"Error fetching Facebook Ads insights for account {account_id}: {str(e)}", exc_info=True)
            return pd.DataFrame()

    @staticmethod
    def to_int(value):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def to_float(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0
