"""Render transactional e-mails from Jinja templates (German default, English fallback-ready).

Each template file ``templates/<locale>/<name>.txt`` starts with ``Subject: ...``, followed by an
empty line and the plain-text body. The HTML part is the same text inside a minimal layout.
"""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

TEMPLATE_DIR = Path(__file__).parent / "templates"
SUPPORTED_LOCALES = ("de", "en")


class EmailTemplate(StrEnum):
    VERIFY_EMAIL = "verify_email"
    PASSWORD_RESET = "password_reset"  # noqa: S105 - template name, not a secret
    INVITATION = "invitation"
    ACCOUNT_EXISTS = "account_exists"
    DELETION_SCHEDULED = "deletion_scheduled"


@dataclass(frozen=True, slots=True)
class RenderedEmail:
    subject: str
    text: str
    html: str


_text_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=False,  # noqa: S701 - plain-text part, never rendered as HTML
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)
_html_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(default=True),
    undefined=StrictUndefined,
)


def render_email(template: EmailTemplate, locale: str, context: dict[str, Any]) -> RenderedEmail:
    locale = locale if locale in SUPPORTED_LOCALES else "de"
    raw = _text_env.get_template(f"{locale}/{template.value}.txt").render(**context)
    header, _, body = raw.partition("\n\n")
    if not header.startswith("Subject: "):
        raise ValueError(f"Template {template} ({locale}) must start with 'Subject: '")
    subject = header.removeprefix("Subject: ").strip()
    html = _html_env.get_template("layout.html").render(
        subject=subject, paragraphs=[p for p in body.strip().split("\n\n") if p], lang=locale
    )
    return RenderedEmail(subject=subject, text=body.strip() + "\n", html=html)
