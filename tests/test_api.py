from datetime import date, timedelta

import httpx
import pytest
import respx
from sqlalchemy import select

from app.config import settings
from app.db_models import Subscriber

# --- /risk river point mismatch ----------------------------------------------

THRESHOLD_POINT = (6.975006, 80.07501)
ENSEMBLE_POINT = (7.025009, 80.07501)  # one cell north


def _history_payload() -> dict:
    """13 years of daily data with a different peak each year."""
    dates, values = [], []
    for year in range(2000, 2013):
        day = date(year, 1, 1)
        while day.year == year:
            dates.append(day.isoformat())
            values.append(100.0 + (year - 2000) * 10 if day.timetuple().tm_yday == 1 else 50.0)
            day += timedelta(days=1)
    return {
        "latitude": THRESHOLD_POINT[0],
        "longitude": THRESHOLD_POINT[1],
        "daily": {"time": dates, "river_discharge": values},
    }


def _flood_handler(request: httpx.Request) -> httpx.Response:
    params = request.url.params
    if params.get("ensemble") == "true":
        members = {f"river_discharge_member{i:02d}": [120.0] for i in range(1, 51)}
        return httpx.Response(
            200,
            json={
                "latitude": ENSEMBLE_POINT[0],
                "longitude": ENSEMBLE_POINT[1],
                "daily": {"time": ["2026-12-17"], "river_discharge": [120.0], **members},
            },
        )
    if "start_date" in params:
        return httpx.Response(200, json=_history_payload())
    # locate_river_point
    return httpx.Response(
        200,
        json={
            "latitude": THRESHOLD_POINT[0],
            "longitude": THRESHOLD_POINT[1],
            "daily": {"time": ["2026-12-17"], "river_discharge": [60.0]},
        },
    )


@pytest.mark.asyncio
async def test_risk_returns_409_when_river_points_differ(client):
    with respx.mock(assert_all_called=False) as mock:
        mock.get(url__startswith=settings.flood_api_url).mock(side_effect=_flood_handler)
        resp = await client.get("/risk", params={"lat": 6.97, "lon": 80.07, "days": 1})

    assert resp.status_code == 409
    assert "differs" in resp.json()["detail"]


# --- subscribers ----------------------------------------------------------------


def _email_sub(location_id: int, contact: str = "someone@example.com") -> dict:
    return {"location_id": location_id, "channel": "email", "contact": contact, "language": "si"}


@pytest.mark.asyncio
async def test_subscribe_returns_unsubscribe_token(client, location_id):
    resp = await client.post("/subscribers", json=_email_sub(location_id))
    assert resp.status_code == 201
    body = resp.json()
    assert body["active"] is True
    assert len(body["unsubscribe_token"]) >= 32


@pytest.mark.asyncio
async def test_duplicate_subscription_returns_409(client, location_id):
    assert (await client.post("/subscribers", json=_email_sub(location_id))).status_code == 201
    # Same address with different case (both parts) and whitespace is still a duplicate.
    dup = await client.post("/subscribers", json=_email_sub(location_id, " SomeOne@EXAMPLE.com "))
    assert dup.status_code == 409


@pytest.mark.asyncio
async def test_invalid_email_returns_422(client, location_id):
    resp = await client.post("/subscribers", json=_email_sub(location_id, "not-an-email"))
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_invalid_telegram_chat_id_returns_422(client, location_id):
    body = {"location_id": location_id, "channel": "telegram", "contact": "@someone", "language": "ta"}
    assert (await client.post("/subscribers", json=body)).status_code == 422


@pytest.mark.asyncio
async def test_unknown_location_returns_404(client, location_id):
    resp = await client.post("/subscribers", json=_email_sub(location_id + 999))
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_unsubscribe_sets_active_false(client, location_id, session_factory):
    token = (await client.post("/subscribers", json=_email_sub(location_id))).json()["unsubscribe_token"]

    resp = await client.delete(f"/subscribers/unsubscribe/{token}")
    assert resp.status_code == 200

    async with session_factory() as session:
        sub = (
            await session.execute(select(Subscriber).where(Subscriber.unsubscribe_token == token))
        ).scalar_one()
    assert sub.active is False


@pytest.mark.asyncio
async def test_unsubscribe_unknown_token_returns_404(client):
    assert (await client.delete("/subscribers/unsubscribe/nope")).status_code == 404


@pytest.mark.asyncio
async def test_resubscribe_after_unsubscribe_reactivates(client, location_id):
    first = (await client.post("/subscribers", json=_email_sub(location_id))).json()
    await client.delete(f"/subscribers/unsubscribe/{first['unsubscribe_token']}")

    again = await client.post("/subscribers", json=_email_sub(location_id))
    assert again.status_code == 201
    assert again.json()["active"] is True
    assert again.json()["unsubscribe_token"] != first["unsubscribe_token"]


# --- admin listing --------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_subscribers_without_token_is_rejected(client, location_id, monkeypatch):
    monkeypatch.setattr(settings, "admin_token", "test-admin-token")
    await client.post("/subscribers", json=_email_sub(location_id))

    resp = await client.get("/subscribers")
    assert resp.status_code in (401, 403)
    assert "someone@example.com" not in resp.text


@pytest.mark.asyncio
async def test_list_subscribers_with_wrong_token_is_rejected(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_token", "test-admin-token")
    resp = await client.get("/subscribers", headers={"X-Admin-Token": "wrong"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_subscribers_rejected_when_admin_token_not_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_token", "change-me")
    resp = await client.get("/subscribers", headers={"X-Admin-Token": "change-me"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_subscribers_with_token_hides_unsubscribe_tokens(client, location_id, monkeypatch):
    monkeypatch.setattr(settings, "admin_token", "test-admin-token")
    await client.post("/subscribers", json=_email_sub(location_id))

    resp = await client.get("/subscribers", headers={"X-Admin-Token": "test-admin-token"})
    assert resp.status_code == 200
    rows = resp.json()
    assert [r["contact"] for r in rows] == ["someone@example.com"]
    assert "unsubscribe_token" not in rows[0]
