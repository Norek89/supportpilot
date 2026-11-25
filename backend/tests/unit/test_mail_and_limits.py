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
    "date": "02.11.2026",
    "support_email": "support@example.de",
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


@pytest.mark.parametrize(("locale", "label"), [("de", "Link öffnen"), ("en", "Open link")])
def test_links_are_clickable_buttons(locale: str, label: str) -> None:
    email = render_email(EmailTemplate.VERIFY_EMAIL, locale, CONTEXT)
    link = 'href="https://app.example.de/verify-email?token=abc"'
    assert email.html.count(link) == 2  # button and fallback link
    assert f">{label}</a>" in email.html
    # The plain-text part keeps the bare link.
    assert "https://app.example.de/verify-email?token=abc" in email.text
    assert "<a " not in email.text


def test_links_cannot_inject_markup() -> None:
    context = {**CONTEXT, "link": 'https://evil.example/"onmouseover="alert(1)'}
    email = render_email(EmailTemplate.VERIFY_EMAIL, "de", context)
    assert 'onmouseover="alert' not in email.html
    assert "javascript:" not in email.html


async def test_rate_limiter_blocks_after_limit() -> None:
    limiter = RateLimiter(MemoryRateLimitStore())
    for _ in range(3):
        await limiter.check("test", "1.2.3.4", limit=3, window_seconds=60)
    with pytest.raises(TooManyRequests):
        await limiter.check("test", "1.2.3.4", limit=3, window_seconds=60)
    # Other identifiers are unaffected.
    await limiter.check("test", "5.6.7.8", limit=3, window_seconds=60)


async def test_rate_limit_holds_across_window_boundary() -> None:
    """Fixed windows would allow 2x the limit around a boundary; the sliding window must not."""
    now = [119.0]  # one second before the 60 s window boundary
    limiter = RateLimiter(MemoryRateLimitStore(), clock=lambda: now[0])
    for _ in range(10):
        await limiter.check("b", "1.2.3.4", limit=10, window_seconds=60)
    now[0] = 121.0  # just after the boundary: previous window still weighs ~97 %
    with pytest.raises(TooManyRequests):
        await limiter.check("b", "1.2.3.4", limit=10, window_seconds=60)


async def test_rate_limit_recovers_after_a_full_window() -> None:
    now = [0.0]
    limiter = RateLimiter(MemoryRateLimitStore(), clock=lambda: now[0])
    for _ in range(3):
        await limiter.check("b", "x", limit=3, window_seconds=60)
    now[0] = 125.0  # two windows later
    await limiter.check("b", "x", limit=3, window_seconds=60)
