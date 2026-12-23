"""The client's branding, in one place.

Everything that names the service (the dashboard header and landing page, situation
reports, Telegram messages, emails) reads it from here, so a client changes it with the
BRAND_* settings in .env, without touching code. The default is a neutral brand.
"""

import re
from dataclasses import asdict, dataclass

from app.config import settings

DEFAULT_NAME = "Flood Intelligence"
DEFAULT_COLOUR = "#1f8fb3"
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass(frozen=True)
class Brand:
    name: str
    logo_url: str
    primary_colour: str
    contact: str


def _clean(text: str, limit: int) -> str:
    """One line, trimmed: brand text goes into headers and messages."""
    return " ".join((text or "").split())[:limit]


def get_brand() -> Brand:
    s = settings
    colour = (s.brand_primary_colour or "").strip()
    logo = (s.brand_logo_url or "").strip()
    # Only https:// addresses or paths on our own site, never javascript: or data: URLs.
    if logo and not (logo.startswith("https://") or logo.startswith("/")):
        logo = ""
    return Brand(
        name=_clean(s.brand_name, 60) or DEFAULT_NAME,
        logo_url=logo,
        primary_colour=colour if _HEX.match(colour) else DEFAULT_COLOUR,
        contact=_clean(s.brand_contact, 160),
    )


def brand_dict() -> dict[str, str]:
    return asdict(get_brand())


def sign_off() -> str:
    """The line that ends every Telegram message and email: the brand and its contact."""
    b = get_brand()
    return f"{b.name} · {b.contact}" if b.contact else b.name
