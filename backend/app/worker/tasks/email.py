from typing import Any

from app.config import get_settings
from app.core.logging import get_logger
from app.mail.sender import OutgoingEmail, SMTPMailer, deliver
from app.worker.celery_app import celery_app

log = get_logger(__name__)


@celery_app.task(
    name="email.send",
    autoretry_for=(OSError,),
    retry_backoff=True,
    retry_backoff_max=600,
    max_retries=8,
)
def send_email(payload: dict[str, Any]) -> None:
    outgoing = OutgoingEmail.from_payload(payload)
    deliver(SMTPMailer(get_settings()), outgoing)
    log.info("email_sent", template=outgoing.template.value)
