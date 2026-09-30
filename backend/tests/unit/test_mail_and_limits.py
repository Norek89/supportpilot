import pytest

from app.core.errors import TooManyRequests
from app.core.rate_limit import MemoryRateLimitStore, RateLimiter
from app.mail.rendering import EmailTemplate, render_email

CONTEXT = {
    "name": "Erika",
    "company_name": "Muster <GmbH>",
    "link": "https://app.example.de/verify-email?token=abc",
    "valid_hours": 48,
    "valid_minutes": 60,
}


@pytest.mark.parametrize("template", list(EmailTemplate))
@pytest.mark.parametrize("locale", ["de", "en"])
def test_every_template_renders(template: EmailTemplate, locale: str) -> None:
    email = render_email(template, locale, CONTEXT)
    assert email.subject
    assert "\n" not in email.subject
    assert email.text.strip()
    assert "<html" in email.html


def test_german_is_default_for_unknown_locale() -> None:
    email = render_email(EmailTemplate.VERIFY_EMAIL, "fr", CONTEXT)
    assert email.subject == "Bitte bestätigen Sie Ihre E-Mail-Adresse"


def test_html_part_escapes_user_content() -> None:
    email = render_email(EmailTemplate.VERIFY_EMAIL, "de", CONTEXT)
    assert "Muster &lt;GmbH&gt;" in email.html
    assert "Muster <GmbH>" not in email.html


async def test_rate_limiter_blocks_after_limit() -> None:
    limiter = RateLimiter(MemoryRateLimitStore())
    for _ in range(3):
        await limiter.check("test", "1.2.3.4", limit=3, window_seconds=60)
    with pytest.raises(TooManyRequests):
        await limiter.check("test", "1.2.3.4", limit=3, window_seconds=60)
    # Other identifiers are unaffected.
    await limiter.check("test", "5.6.7.8", limit=3, window_seconds=60)
