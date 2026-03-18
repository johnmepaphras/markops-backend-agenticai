"""Base integration class for all third-party API integrations."""

import asyncio
from abc import ABC, abstractmethod
from typing import Any, TypeVar

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.logging_config import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


class IntegrationError(Exception):
    """Base exception for integration errors."""

    pass


class RateLimitError(IntegrationError):
    """Exception raised when rate limit is exceeded."""

    pass


class AuthenticationError(IntegrationError):
    """Exception raised when authentication fails."""

    pass


class MarketingIntegrationStrategy(ABC):
    """
    Abstract Base Class for Marketing Integration Strategies.
    Enforces a common interface for all marketing data platforms.
    """

    @abstractmethod
    def validate_credentials(self) -> tuple[bool, str]:
        """Validate that all required credentials are present."""
        pass

    @abstractmethod
    async def authenticate(self) -> bool:
        """Authenticate with the third-party API."""
        pass

    @abstractmethod
    async def fetch_historical_data(self, start_date: str, end_date: str) -> Any:
        """Fetch historical performance data in a standardized format."""
        pass

    @abstractmethod
    def get_platform_name(self) -> str:
        """Return the unique name of the platform."""
        pass


class BaseIntegration(ABC):
    """
    Base class for all third-party integrations.
    
    Provides common functionality for:
    - HTTP client management
    - Rate limiting with exponential backoff
    - Error handling and retry logic
    - Credential management
    """

    def __init__(self, api_key: str | None = None, base_url: str | None = None):
        """
        Initialize the integration.
        
        Args:
            api_key: API key for authentication
            base_url: Base URL for the API
        """
        self.api_key = api_key
        self.base_url = base_url
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "BaseIntegration":
        """Async context manager entry."""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit."""
        await self.disconnect()

    async def connect(self) -> None:
        """Initialize HTTP client (only if base_url is provided)."""
        if not self.base_url:
            # Facebook Ads, SDK-based integrations skip HTTP client
            logger.info(
                "integration_http_client_skipped",
                integration=self.__class__.__name__,
            )
            return

        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=30.0,
                headers=self._get_headers(),
            )
            logger.info(
                "integration_connected",
                integration=self.__class__.__name__,
            )

    async def disconnect(self) -> None:
        """Close HTTP client."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
            logger.info(
                "integration_disconnected",
                integration=self.__class__.__name__,
            )

    def _get_headers(self) -> dict[str, str]:
        """
        Get HTTP headers for API requests.
        
        Returns:
            Dictionary of headers
        """
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "MarkOps/0.1.0",
        }
        
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        return headers

    @retry(
        retry=retry_if_exception_type((httpx.HTTPError, RateLimitError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    async def _make_request(
        self,
        method: str,
        endpoint: str,
        params: dict[str, Any] | None = None,
        json_data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Make an HTTP request with retry logic.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint
            params: Query parameters
            json_data: JSON request body
            
        Returns:
            Response data as dictionary
            
        Raises:
            RateLimitError: If rate limit is exceeded
            AuthenticationError: If authentication fails
            IntegrationError: For other API errors
        """
        if self._client is None:
            await self.connect()

        try:
            response = await self._client.request(
                method=method,
                url=endpoint,
                params=params,
                json=json_data,
            )

            # Handle rate limiting
            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", 60))
                logger.warning(
                    "rate_limit_exceeded",
                    integration=self.__class__.__name__,
                    retry_after=retry_after,
                )
                await asyncio.sleep(retry_after)
                raise RateLimitError("Rate limit exceeded")

            # Handle authentication errors
            if response.status_code == 401:
                logger.error(
                    "authentication_failed",
                    integration=self.__class__.__name__,
                )
                raise AuthenticationError("Authentication failed")

            # Raise for other HTTP errors
            response.raise_for_status()

            return response.json()

        except httpx.HTTPError as e:
            logger.error(
                "http_error",
                integration=self.__class__.__name__,
                error=str(e),
            )
            raise IntegrationError(f"HTTP error: {e}")

    @abstractmethod
    async def authenticate(self) -> bool:
        """
        Authenticate with the API.
        
        Returns:
            True if authentication successful
        """
        pass

    @abstractmethod
    async def fetch_data(self, **kwargs) -> dict[str, Any]:
        """
        Fetch data from the API.
        
        Args:
            **kwargs: Integration-specific parameters
            
        Returns:
            Fetched data
        """
        pass

    @abstractmethod
    async def sync(self, **kwargs) -> None:
        """
        Sync data from the API to the database.
        
        Args:
            **kwargs: Integration-specific parameters
        """
        pass
