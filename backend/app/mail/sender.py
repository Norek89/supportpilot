"""E-mail delivery.

``Mailer`` sends a rendered message (SMTP in production, memory in tests).
``EmailDispatcher`` decides *when*: queued via Celery (default) or inline.
"""

import smtplib
import ssl
from dataclasses import asdict, dataclass, field
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Any, Protocol

import anyio

from app.config import EmailDelivery, Settings
from app.mail.rendering import EmailTemplate, RenderedEmail, render_email


@dataclass(frozen=True, slots=True)
class OutgoingEmail:
    to: str
    template: EmailTemplate
    locale: str
    context: dict[str, Any] = field(default_factory=dict)

    def to_payload(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["template"] = self.template.value
        return payload

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "OutgoingEmail":
        return cls(
            to=payload["to"],
            template=EmailTemplate(payload["template"]),
            locale=payload["locale"],
            context=payload.get("context", {}),
        )


class Mailer(Protocol):
    def send(self, to: str, email: RenderedEmail) -> None: ...


class SMTPMailer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send(self, to: str, email: RenderedEmail) -> None:
        s = self.settings
        message = EmailMessage()
        message["From"] = s.mail_from
        message["To"] = to
        message["Subject"] = email.subject
        message["Message-ID"] = make_msgid(domain=s.mail_from.rsplit("@", 1)[-1].strip(">"))
        message.set_content(email.text)
        message.add_alternative(email.html, subtype="html")

        context = ssl.create_default_context()
        smtp: smtplib.SMTP
        if s.smtp_ssl:
            smtp = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=context, timeout=15)
        else:
            smtp = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15)
        with smtp:
            if s.smtp_starttls and not s.smtp_ssl:
                smtp.starttls(context=context)
            if s.smtp_username and s.smtp_password:
                smtp.login(s.smtp_username, s.smtp_password.get_secret_value())
            smtp.send_message(message)


class MemoryMailer:
    """Collects messages; used by tests."""

    def __init__(self) -> None:
        self.outbox: list[tuple[str, RenderedEmail]] = []

    def send(self, to: str, email: RenderedEmail) -> None:
        self.outbox.append((to, email))


def deliver(mailer: Mailer, outgoing: OutgoingEmail) -> None:
    mailer.send(outgoing.to, render_email(outgoing.template, outgoing.locale, outgoing.context))


class EmailDispatcher(Protocol):
    async def dispatch(self, outgoing: OutgoingEmail) -> None: ...


class InlineDispatcher:
    def __init__(self, mailer: Mailer) -> None:
        self.mailer = mailer

    async def dispatch(self, outgoing: OutgoingEmail) -> None:
        await anyio.to_thread.run_sync(deliver, self.mailer, outgoing)


class CeleryDispatcher:
    async def dispatch(self, outgoing: OutgoingEmail) -> None:
        from app.worker.tasks.email import send_email

        await anyio.to_thread.run_sync(send_email.delay, outgoing.to_payload())


_dispatcher: EmailDispatcher | None = None


def init_dispatcher(settings: Settings, dispatcher: EmailDispatcher | None = None) -> None:
    global _dispatcher
    if dispatcher is not None:
        _dispatcher = dispatcher
    elif settings.email_delivery == EmailDelivery.CELERY:
        _dispatcher = CeleryDispatcher()
    else:
        _dispatcher = InlineDispatcher(SMTPMailer(settings))


def get_dispatcher() -> EmailDispatcher:
    if _dispatcher is None:
        raise RuntimeError("E-mail dispatcher not initialised")
    return _dispatcher
