import asyncio

from app.config import get_settings
from app.db import Database
from app.modules.privacy.maintenance import run_maintenance
from app.providers.storage import LocalStorage
from app.worker.celery_app import celery_app


async def _run() -> None:
    settings = get_settings()
    database = Database(settings)
    try:
        await run_maintenance(database, LocalStorage(settings.storage_path))
    finally:
        await database.dispose()


@celery_app.task(name="maintenance.daily", acks_late=True)
def daily_maintenance_task() -> None:
    """Retention deletion, expired tokens and scheduled company purges (scheduled by beat)."""
    asyncio.run(_run())
