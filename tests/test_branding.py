"""Branding comes from settings only, is sanitised, and reaches messages and the public API."""

import pytest

from app import branding
from app.alerts.templates import build_alert_message, build_all_clear_message, build_test_message
from app.config import settings


@pytest.fixture
def brand_settings(monkeypatch):
    s = settings

    def set_brand(**kw):
        for k, v in kw.items():
            monkeypatch.setattr(s, k, v)

    return set_brand


def test_default_brand_is_neutral(brand_settings):
    brand_settings(brand_name="", brand_logo_url="", brand_primary_colour="", brand_contact="")
    b = branding.get_brand()
    assert b.name == "Flood Intelligence"
    assert b.primary_colour == branding.DEFAULT_COLOUR
    assert b.logo_url == "" and b.contact == ""
    assert branding.sign_off() == "Flood Intelligence"


def test_brand_values_are_cleaned(brand_settings):
    brand_settings(
        brand_name="  Ministry\nof   Water  ",
        brand_logo_url="javascript:alert(1)",
        brand_primary_colour="red",
        brand_contact="Duty desk: +94 11 000 0000",
    )
    b = branding.get_brand()
    assert b.name == "Ministry of Water"
    assert b.logo_url == ""  # only https:// or a path on our site
    assert b.primary_colour == branding.DEFAULT_COLOUR
    assert branding.sign_off() == "Ministry of Water · Duty desk: +94 11 000 0000"


def test_https_logo_and_hex_colour_are_kept(brand_settings):
    brand_settings(brand_name="River Agency", brand_logo_url="https://example.org/logo.svg", brand_primary_colour="#0a5c36")
    b = branding.get_brand()
    assert (b.logo_url, b.primary_colour) == ("https://example.org/logo.svg", "#0a5c36")


def test_every_message_is_signed_and_still_ends_with_stop(brand_settings):
    brand_settings(brand_name="River Agency", brand_contact="hotline 117")
    for message in (
        build_alert_message("Kelani Ganga", "High", "2026-12-24", 0.7, 0.2, 120.0, "LK"),
        build_all_clear_message("Kelani Ganga", "LK"),
        build_test_message("Kelani Ganga", "LK"),
    ):
        lines = message.splitlines()
        assert "River Agency · hotline 117" in lines
        assert lines[-1] == "Send /stop to stop these alerts."
        assert "Follow official warnings from your national disaster authority" in message


@pytest.mark.asyncio
async def test_public_brand_endpoint_gives_only_brand_fields(client, brand_settings):
    brand_settings(brand_name="River Agency", brand_contact="hotline 117")
    r = await client.get("/public/brand")
    assert r.status_code == 200
    assert set(r.json()) == {"name", "logo_url", "primary_colour", "contact", "region", "telegram_ready"}
    assert r.json()["name"] == "River Agency"
