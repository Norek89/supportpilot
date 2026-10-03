from celery import Celery
from celery.schedules import crontab

# Register every ORM model before tasks run (mapper relationships span modules).
import app.models  # noqa: F401
from app.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level, json=settings.is_production)

celery_app = Celery(
    "supportpilot",
    broker=str(settings.redis_url),
    include=[
        "app.worker.tasks.email",
        "app.worker.tasks.knowledge",
        "app.worker.tasks.maintenance",
    ],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_backend=None,
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    timezone="UTC",
    # Run by the separate `scheduler` container (celery beat); 03:15 UTC = night in Germany.
    beat_schedule={
        "daily-maintenance": {
            "task": "maintenance.daily",
            "schedule": crontab(hour=3, minute=15),
        },
    },
)
