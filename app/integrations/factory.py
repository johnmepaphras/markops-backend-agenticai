from typing import Dict, Type
from app.integrations.base import MarketingIntegrationStrategy
from app.integrations.google_ads.client import GoogleAdsClient
from app.integrations.facebook_ads.client import FacebookAdsClient

class IntegrationFactory:
    """
    Factory for instantiating marketing platform strategies.
    """
    
    _strategies: Dict[str, Type[MarketingIntegrationStrategy]] = {
        "google_analytics": GoogleAdsClient,
        "facebook_ads": FacebookAdsClient,
    }

    @classmethod
    def get_strategy(cls, source_type: str, credentials: dict) -> MarketingIntegrationStrategy:
        """
        Return an instance of the requested strategy.
        """
        strategy_class = cls._strategies.get(source_type)
        if not strategy_class:
            raise ValueError(f"Unsupported integration source type: {source_type}")
        
        # Instantiate with credentials
        return strategy_class(credentials=credentials)

    @classmethod
    def register_strategy(cls, source_type: str, strategy_class: Type[MarketingIntegrationStrategy]):
        """
        Allow dynamic registration of new strategies (e.g. LinkedIn).
        """
        cls._strategies[source_type] = strategy_class
