"""Application configuration management using Pydantic Settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, PostgresDsn, RedisDsn, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="MarkOps", alias="APP_NAME")
    app_version: str = Field(default="0.1.0", alias="APP_VERSION")
    debug: bool = Field(default=True, alias="INFO")
    environment: Literal["development", "dev", "staging", "production", "prod"] = Field(
        default="dev", alias="ENVIRONMENT"
    )

    # Server
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8000, alias="PORT")

    # Database
    database_url: PostgresDsn = Field(
        default="postgresql+asyncpg://markops:markops@localhost:5432/markops",
        alias="DATABASE_URL",
    )
    database_pool_size: int = Field(default=20, alias="DATABASE_POOL_SIZE")
    database_max_overflow: int = Field(default=10, alias="DATABASE_MAX_OVERFLOW")

    # Redis
    redis_url: RedisDsn = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    cache_ttl: int = Field(default=3600, alias="CACHE_TTL")

    # JWT Authentication
    secret_key: str = Field(..., alias="SECRET_KEY")
    algorithm: str = Field(default="HS256", alias="ALGORITHM")
    access_token_expire_minutes: int = Field(default=15, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    refresh_token_expire_days: int = Field(default=7, alias="REFRESH_TOKEN_EXPIRE_DAYS")

    # CORS
    cors_origins: str = Field(
        default="http://localhost:3000,http://localhost:8000,http://localhost:8080,https://markops.slikk.ai,https://markopsdev.slikk.ai",
        alias="CORS_ORIGINS",
    )
    cors_credentials: bool = Field(default=True, alias="CORS_CREDENTIALS")
    cors_methods: str = Field(default="*", alias="CORS_METHODS")
    cors_headers: str = Field(default="*", alias="CORS_HEADERS")

    @property
    def cors_origins_list(self) -> list[str]:
        """Get CORS origins as a list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
    
    @property
    def cors_methods_list(self) -> list[str]:
        """Get CORS methods as a list."""
        if self.cors_methods == "*":
            return ["*"]
        return [method.strip() for method in self.cors_methods.split(",") if method.strip()]
    
    @property
    def cors_headers_list(self) -> list[str]:
        """Get CORS headers as a list."""
        if self.cors_headers == "*":
            return ["*"]
        return [header.strip() for header in self.cors_headers.split(",") if header.strip()]

    # Celery
    # Celery
    # celery_broker_url: str | None = Field(
    #     default=None, alias="CELERY_BROKER_URL"
    # )
    # celery_result_backend: str | None = Field(
    #     default=None, alias="CELERY_RESULT_BACKEND"
    # )

    # @model_validator(mode="after")
    # def set_celery_defaults(self) -> "Settings":
    #     """Set Celery defaults based on Redis URL if not provided."""
    #     if not self.celery_broker_url:
    #         self.celery_broker_url = f"{str(self.redis_url)}/1"
    #     if not self.celery_result_backend:
    #         self.celery_result_backend = f"{str(self.redis_url)}/2"
    #     return self

    # SEMrush
    semrush_api_key: str = Field(default="", alias="SEMRUSH_API_KEY")
    semrush_base_url: str = Field(
        default="https://api.semrush.com", alias="SEMRUSH_BASE_URL"
    )

    # Facebook Ads
    facebook_app_id: str = Field(default="", alias="FACEBOOK_APP_ID")
    facebook_app_secret: str = Field(default="", alias="FACEBOOK_APP_SECRET")
    facebook_access_token: str = Field(default="", alias="FACEBOOK_ACCESS_TOKEN")

    # Google Ads
    google_ads_client_id: str = Field(default="", alias="GOOGLE_ADS_CLIENT_ID")
    google_ads_client_secret: str = Field(default="", alias="GOOGLE_ADS_CLIENT_SECRET")
    google_ads_developer_token: str = Field(default="", alias="GOOGLE_ADS_DEVELOPER_TOKEN")
    google_ads_refresh_token: str = Field(default="", alias="GOOGLE_ADS_REFRESH_TOKEN")
    google_ads_customer_id: str = Field(default="", alias="GOOGLE_ADS_CUSTOMER_ID")

    # Google Sheets
    google_sheets_credentials_file: str = Field(
        default="credentials/google-sheets-service-account.json",
        alias="GOOGLE_SHEETS_CREDENTIALS_FILE",
    )
    google_sheets_scopes: str = Field(
        default="https://www.googleapis.com/auth/spreadsheets,https://www.googleapis.com/auth/drive",
        alias="GOOGLE_SHEETS_SCOPES",
    )

    @property
    def google_sheets_scopes_list(self) -> list[str]:
        """Get Google Sheets scopes as a list."""
        return [scope.strip() for scope in self.google_sheets_scopes.split(",") if scope.strip()]

    # Looker Studio
    looker_studio_api_key: str = Field(default="", alias="LOOKER_STUDIO_API_KEY")

    # LLM Configuration
    llm_provider: Literal["openai", "anthropic", "ollama"] = Field(
        default="openai", alias="LLM_PROVIDER"
    )
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4-turbo-preview", alias="OPENAI_MODEL")
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    anthropic_model: str = Field(
        default="claude-3-opus-20240229", alias="ANTHROPIC_MODEL"
    )
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="llama2", alias="OLLAMA_MODEL")

    # Rate Limiting
    rate_limit_per_minute: int = Field(default=60, alias="RATE_LIMIT_PER_MINUTE")
    rate_limit_burst: int = Field(default=10, alias="RATE_LIMIT_BURST")

    # Logging
    log_level: str = Field(default="DEBUG", alias="LOG_LEVEL")
    log_format: Literal["json", "console"] = Field(default="json", alias="LOG_FORMAT")

    # Monitoring
    enable_metrics: bool = Field(default=True, alias="ENABLE_METRICS")
    metrics_port: int = Field(default=9090, alias="METRICS_PORT")

    # AI Alert Thresholds
    alert_spend_increase_threshold: float = Field(default=0.25, alias="ALERT_SPEND_INCREASE_THRESHOLD")
    alert_conversions_decrease_threshold: float = Field(default=0.20, alias="ALERT_CONVERSIONS_DECREASE_THRESHOLD")
    alert_ctr_drop_threshold: float = Field(default=0.15, alias="ALERT_CTR_DROP_THRESHOLD")
    alert_cpc_increase_threshold: float = Field(default=0.20, alias="ALERT_CPC_INCREASE_THRESHOLD")
    alert_roas_drop_threshold: float = Field(default=0.20, alias="ALERT_ROAS_DROP_THRESHOLD")


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
