"""Render transactional e-mails from Jinja templates (German default, English fallback-ready).

Each template file ``templates/<locale>/<name>.txt`` starts with ``Subject: ...``, followed by an
empty line and the plain-text body. The HTML part is the same text inside a minimal layout; a line
that consists of a link becomes a button, other links become clickable.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markupsafe import Markup, escape

TEMPLATE_DIR = Path(__file__).parent / "templates"
SUPPORTED_LOCALES = ("de", "en")

_URL = re.compile(r"https?://[^\s<>\"']+")
_BUTTON_TEXT = {
    "de": ("Link öffnen", "Falls der Button nicht funktioniert, öffnen Sie diesen Link:"),
    "en": ("Open link", "If the button does not work, open this link:"),
}
_BUTTON = Markup(
    '<a href="{url}" style="display:inline-block;margin:4px 0 12px;padding:12px 22px;'
    "background:#2553e6;color:#ffffff;border-radius:6px;text-decoration:none;"
    'font-weight:bold;">{label}</a><br />'
    '<span style="font-size:12px;color:#6b7280;">{hint}<br />'
    '<a href="{url}" style="color:#2553e6;word-break:break-all;">{url}</a></span>'
)
_LINK = Markup('<a href="{url}" style="color:#2553e6;">{url}</a>')


def _html_paragraph(text: str, locale: str) -> Markup:
    """Escapes the text; a line that is only a link becomes a button, other links anchors."""
    label, hint = _BUTTON_TEXT[locale]
    lines: list[Markup] = []
    for line in text.split("\n"):
        if _URL.fullmatch(line.strip()):
            lines.append(_BUTTON.format(url=line.strip(), label=label, hint=hint))
            continue
        parts: list[Markup] = []
        last = 0
        for match in _URL.finditer(line):
            parts.append(escape(line[last : match.start()]))
            parts.append(_LINK.format(url=match.group(0)))
            last = match.end()
        parts.append(escape(line[last:]))
        lines.append(Markup("").join(parts))
    return Markup("<br />").join(lines)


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
        subject=subject,
        paragraphs=[_html_paragraph(p, locale) for p in body.strip().split("\n\n") if p],
        lang=locale,
    )
    return RenderedEmail(subject=subject, text=body.strip() + "\n", html=html)
