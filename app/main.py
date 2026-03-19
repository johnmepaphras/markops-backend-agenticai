"""Main FastAPI application."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import make_asgi_app
from slowapi.errors import RateLimitExceeded

from app.limiter import limiter
from app.analytics.cron_service import (
    fetch_facebook_analytics_data,
    fetch_facebook_analytics_data_history,
    fetch_google_analytics_data,
    fetch_google_analytics_data_history,
)
from app.config import get_settings
from app.logging_config import configure_logging, get_logger
from app.middleware.rate_limit import RateLimitMiddleware

# Import routers
from app.auth.router import router as auth_router
from app.ai.router import router as ai_router
from app.analytics.router import router as analytics_router
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
# from app.analytics.router import router as analytics_router
# from app.dashboard.router import router as dashboard_router

settings = get_settings()
configure_logging()
logger = get_logger(__name__)
scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan manager for startup and shutdown events.
    
    Args:
        app: FastAPI application instance
    """
    # Startup
    logger.info(
        "application_startup",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )
    scheduler.add_job(
        fetch_google_analytics_data,
        #IntervalTrigger(seconds=60),
        CronTrigger(hour=0, minute=0, timezone="Asia/Kolkata"),  # Midnight
        id="ga_midnight_job",
        replace_existing=True,
    )
    scheduler.add_job(
        fetch_facebook_analytics_data,
        #IntervalTrigger(seconds=60),
        CronTrigger(hour=2, minute=0, timezone="Asia/Kolkata"),  # 2AM
        id="fa_midnight_job",
        replace_existing=True,
    )
    scheduler.add_job(
        fetch_google_analytics_data_history,
        # IntervalTrigger(seconds=60),
        CronTrigger(
            day_of_week="sun", hour=0, minute=0, timezone="Asia/Kolkata"
        ),  # Sunday
        id="ga_history_job",
        replace_existing=True,
    )
    scheduler.add_job(
        fetch_facebook_analytics_data_history,
        # IntervalTrigger(seconds=60),
        CronTrigger(
            day_of_week="sun", hour=2, minute=0, timezone="Asia/Kolkata"
        ),  # Sunday 2AM
        id="fa_history_job",
        replace_existing=True,
    )
    scheduler.start()
    
    # Debug Redis Config
    # Redact sensitive info
    # redis_url_safe = str(settings.redis_url)
    # if "@" in redis_url_safe:
    #     # Simple redaction
    #     parts = redis_url_safe.split("@")
    #     redis_url_safe = f"redis://***@{parts[-1]}"
    
    # logger.info(
    #     "redis_configuration",
    #     redis_url_configured=redis_url_safe,
    #     celery_broker=settings.celery_broker_url,
    # )
    
    # TODO: Initialize database connection pool
    # TODO: Initialize Redis connection
    # TODO: Warm up caches
    
    yield
    scheduler.shutdown()
    
    # Shutdown
    logger.info("application_shutdown")
    # TODO: Close database connections
    # TODO: Close Redis connections


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Marketing Operations Platform with AI Intelligence",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/api/v1/openapi.json",
    lifespan=lifespan,
)

api_v1_router = APIRouter(prefix="/api/v1")

# Add rate limiting middleware (production)
if settings.environment == "production":
    app.add_middleware(
        RateLimitMiddleware,
        calls=settings.rate_limit_per_minute,
        period=60,
    )

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=settings.cors_credentials,
    allow_methods=settings.cors_methods_list,
    allow_headers=settings.cors_headers_list,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, lambda r, e: JSONResponse(
    status_code=429,
    content={"detail": "Rate limit exceeded"}
))
# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["http://localhost:3000", "http://localhost:8000", "http://localhost:8000/", "localhost:8000", "localhost:8000/", "http://localhost:8080", "http://localhost:8080/", "localhost:8080", "localhost:8080/"],
#     allow_credentials=True,
#     allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
#     allow_headers=["*"],
# )

# Mount Prometheus metrics endpoint
if settings.enable_metrics:
    metrics_app = make_asgi_app()
    app.mount("/metrics", metrics_app)


# Health check endpoint
@app.get("/health", tags=["Health"])
async def health_check() -> JSONResponse:
    """
    Health check endpoint for monitoring.
    
    Returns:
        JSON response with health status
    """
    return JSONResponse(
        content={
            "status": "healthy",
            "app": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
        }
    )


# Root endpoint
@app.get("/", tags=["Root"])
async def root() -> dict[str, str]:
    """
    Root endpoint with API information.
    
    Returns:
        API information
    """

    return {
        "message": f"Welcome to {settings.app_name}",
        "version": settings.app_version,
        "docs": "/docs",
    }

@app.get("/populate", tags=["Populate"])
async def populate() -> dict[str, str]:
    """
    Root endpoint with API information.
    
    Returns:
        API information
    """

    print('populating facebook analytics data')
    await fetch_facebook_analytics_data_history()

    # print('populating google analytics data')
    # await fetch_google_analytics_data_history()
    return {
        "message": "populated fb data",
    }


# Register routers with API versioning
api_v1_router.include_router(auth_router, prefix="/auth", tags=["Authentication"])
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(ai_router, prefix="/ai", tags=["AI"])
# app.include_router(dashboard_router, prefix="/api/v1/dashboard", tags=["Dashboard"])
app.include_router(api_v1_router)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )
