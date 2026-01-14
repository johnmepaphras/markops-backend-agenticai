"""SEMrush API client."""

from typing import Any

from app.config import get_settings
from app.integrations.base import BaseIntegration
from app.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()


class SEMrushClient(BaseIntegration):
    """Client for SEMrush API integration."""

    def __init__(self):
        """Initialize SEMrush client."""
        super().__init__(
            api_key=settings.semrush_api_key,
            base_url=settings.semrush_base_url,
        )

    def _get_headers(self) -> dict[str, str]:
        """Override to use SEMrush-specific auth."""
        return {
            "Content-Type": "application/json",
            "User-Agent": "MarkOps/0.1.0",
        }

    async def authenticate(self) -> bool:
        """
        Verify API key is valid.
        
        Returns:
            True if authentication successful
        """
        try:
            # Test API key with a simple request
            await self._make_request(
                "GET",
                "/",
                params={"key": self.api_key, "type": "domain_ranks", "domain": "example.com"},
            )
            logger.info("semrush_authentication_successful")
            return True
        except Exception as e:
            logger.error("semrush_authentication_failed", error=str(e))
            return False

    async def fetch_data(self, **kwargs) -> dict[str, Any]:
        """
        Fetch data from SEMrush API.
        
        Args:
            **kwargs: SEMrush-specific parameters
            
        Returns:
            Fetched data
        """
        report_type = kwargs.get("type", "domain_overview")
        domain = kwargs.get("domain")
        database = kwargs.get("database", "us")

        params = {
            "key": self.api_key,
            "type": report_type,
            "domain": domain,
            "database": database,
            "export_columns": kwargs.get("export_columns", ""),
        }

        return await self._make_request("GET", "/", params=params)

    async def get_domain_overview(self, domain: str, database: str = "us") -> dict[str, Any]:
        """
        Get domain overview data.
        
        Args:
            domain: Domain name
            database: Database region (us, uk, etc.)
            
        Returns:
            Domain overview data
        """
        return await self.fetch_data(
            type="domain_ranks",
            domain=domain,
            database=database,
            export_columns="Dn,Rk,Or,Ot,Oc,Ad",
        )

    async def get_organic_keywords(
        self, domain: str, database: str = "us", limit: int = 100
    ) -> dict[str, Any]:
        """
        Get organic keywords for a domain.
        
        Args:
            domain: Domain name
            database: Database region
            limit: Number of keywords to fetch
            
        Returns:
            Organic keywords data
        """
        return await self.fetch_data(
            type="domain_organic",
            domain=domain,
            database=database,
            export_columns="Ph,Po,Nq,Cp,Co,Tr,Tc,Nr,Td",
            display_limit=limit,
        )

    async def get_backlinks(self, domain: str, limit: int = 100) -> dict[str, Any]:
        """
        Get backlinks for a domain.
        
        Args:
            domain: Domain name
            limit: Number of backlinks to fetch
            
        Returns:
            Backlinks data
        """
        return await self.fetch_data(
            type="backlinks",
            domain=domain,
            export_columns="source_url,source_title,target_url,anchor,external_num",
            display_limit=limit,
        )

    async def get_keyword_difficulty(self, keyword: str, database: str = "us") -> dict[str, Any]:
        """
        Get keyword difficulty score.
        
        Args:
            keyword: Keyword phrase
            database: Database region
            
        Returns:
            Keyword difficulty data
        """
        return await self.fetch_data(
            type="phrase_kdi",
            phrase=keyword,
            database=database,
            export_columns="Ph,Kd",
        )

    async def sync(self, **kwargs) -> None:
        """
        Sync SEMrush data to database.
        
        Args:
            **kwargs: Sync parameters (domain, database, etc.)
        """
        domain = kwargs.get("domain")
        if not domain:
            raise ValueError("Domain is required for SEMrush sync")

        logger.info("semrush_sync_started", domain=domain)

        try:
            # Fetch domain overview
            overview = await self.get_domain_overview(domain)
            
            # Fetch organic keywords
            keywords = await self.get_organic_keywords(domain)
            
            # Fetch backlinks
            backlinks = await self.get_backlinks(domain)

            # TODO: Store data in database
            logger.info(
                "semrush_sync_completed",
                domain=domain,
                overview_count=len(overview),
                keywords_count=len(keywords),
                backlinks_count=len(backlinks),
            )

        except Exception as e:
            logger.error("semrush_sync_failed", domain=domain, error=str(e))
            raise
