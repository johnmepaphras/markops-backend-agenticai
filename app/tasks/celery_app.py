"""Celery application configuration."""

from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

settings = get_settings()

# Create Celery app
celery_app = Celery(
    "markops",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.tasks.sync_tasks",
        "app.tasks.report_tasks",
    ],
)

# Configure Celery
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 minutes
    task_soft_time_limit=25 * 60,  # 25 minutes
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=1000,
)

# Configure periodic tasks
celery_app.conf.beat_schedule = {
    # Sync SEMrush data daily at 2 AM
    "sync-semrush-daily": {
        "task": "app.tasks.sync_tasks.sync_semrush_data",
        "schedule": crontab(hour=2, minute=0),
    },
    # Sync Facebook Ads data every 6 hours
    "sync-facebook-ads": {
        "task": "app.tasks.sync_tasks.sync_facebook_ads_data",
        "schedule": crontab(minute=0, hour="*/6"),
    },
    # Sync Google Ads data every 6 hours
    "sync-google-ads": {
        "task": "app.tasks.sync_tasks.sync_google_ads_data",
        "schedule": crontab(minute=0, hour="*/6"),
    },
    # Sync all integrations daily at 3 AM
    "sync-all-integrations": {
        "task": "app.tasks.sync_tasks.sync_all_integrations",
        "schedule": crontab(hour=3, minute=0),
    },
}
