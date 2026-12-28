from datetime import date, timedelta

import httpx
import pytest
import respx
from sqlalchemy import select

from app.config import settings
from app.db_models import Location, Subscriber

ADMIN = {"X-Admin-Token": "test-admin-token"}


@pytest.fixture(autouse=True)
def admin_token(monkeypatch):
    monkeypatch.setattr(settings, "admin_token", "test-admin-token")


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
    resp = await client.post("/subscribers", json=_email_sub(location_id), headers=ADMIN)
    assert resp.status_code == 201
    body = resp.json()
    assert body["active"] is True
    assert len(body["unsubscribe_token"]) >= 32


@pytest.mark.asyncio
async def test_duplicate_subscription_returns_409(client, location_id):
    assert (await client.post("/subscribers", json=_email_sub(location_id), headers=ADMIN)).status_code == 201
    # Same address with different case (both parts) and whitespace is still a duplicate.
    dup = await client.post("/subscribers", json=_email_sub(location_id, " SomeOne@EXAMPLE.com "), headers=ADMIN)
    assert dup.status_code == 409


@pytest.mark.asyncio
async def test_invalid_email_returns_422(client, location_id):
    resp = await client.post("/subscribers", json=_email_sub(location_id, "not-an-email"), headers=ADMIN)
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_invalid_telegram_chat_id_returns_422(client, location_id):
    body = {"location_id": location_id, "channel": "telegram", "contact": "@someone", "language": "ta"}
    assert (await client.post("/subscribers", json=body, headers=ADMIN)).status_code == 422


@pytest.mark.asyncio
async def test_unknown_location_returns_404(client, location_id):
    resp = await client.post("/subscribers", json=_email_sub(location_id + 999), headers=ADMIN)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_unsubscribe_sets_active_false(client, location_id, session_factory):
    token = (await client.post("/subscribers", json=_email_sub(location_id), headers=ADMIN)).json()["unsubscribe_token"]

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
    first = (await client.post("/subscribers", json=_email_sub(location_id), headers=ADMIN)).json()
    await client.delete(f"/subscribers/unsubscribe/{first['unsubscribe_token']}")

    again = await client.post("/subscribers", json=_email_sub(location_id), headers=ADMIN)
    assert again.status_code == 201
    assert again.json()["active"] is True
    assert again.json()["unsubscribe_token"] != first["unsubscribe_token"]


# --- admin listing --------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_subscribers_without_token_is_rejected(client, location_id, monkeypatch):
    monkeypatch.setattr(settings, "admin_token", "test-admin-token")
    await client.post("/subscribers", json=_email_sub(location_id), headers=ADMIN)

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
    await client.post("/subscribers", json=_email_sub(location_id), headers=ADMIN)

    resp = await client.get("/subscribers", headers={"X-Admin-Token": "test-admin-token"})
    assert resp.status_code == 200
    rows = resp.json()
    assert [r["contact"] for r in rows] == ["someone@example.com"]
    assert "unsubscribe_token" not in rows[0]


# --- case insensitive duplicates ------------------------------------------------


async def _add_old_subscriber(session_factory, location_id: int, contact: str, active: bool) -> None:
    """A row as saved before emails were lowercased."""
    async with session_factory() as session:
        session.add(
            Subscriber(
                location_id=location_id,
                channel="email",
                contact=contact,
                active=active,
                unsubscribe_token=f"old-{contact}",
            )
        )
        await session.commit()


@pytest.mark.asyncio
async def test_duplicate_of_old_mixed_case_row_returns_409(client, location_id, session_factory):
    await _add_old_subscriber(session_factory, location_id, "SomeOne@example.com", active=True)
    resp = await client.post("/subscribers", json=_email_sub(location_id, "someone@example.com"), headers=ADMIN)
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_active_row_wins_when_old_rows_duplicate_each_other(client, location_id, session_factory):
    await _add_old_subscriber(session_factory, location_id, "someone@example.com", active=False)
    await _add_old_subscriber(session_factory, location_id, "SomeOne@example.com", active=True)
    resp = await client.post("/subscribers", json=_email_sub(location_id, "SOMEONE@example.com"), headers=ADMIN)
    assert resp.status_code == 409


# --- river_confirmed --------------------------------------------------------------

NEAREST_CELL = (6.925, 80.075)
MAIN_RIVER_CELL = (6.975, 80.075)


def _mock_rivers(mock: respx.MockRouter, main_river_mean: float) -> None:
    """Every cell carries 8 m3/s except the main river cell."""

    def snap(x: float) -> float:
        return round(round((x - 0.025) / 0.05) * 0.05 + 0.025, 6)

    def handler(request: httpx.Request) -> httpx.Response:
        cell = (snap(float(request.url.params["latitude"])), snap(float(request.url.params["longitude"])))
        mean = main_river_mean if cell == MAIN_RIVER_CELL else 8.0
        return httpx.Response(
            200,
            json={
                "latitude": cell[0],
                "longitude": cell[1],
                "daily": {"time": ["2026-12-16"], "river_discharge": [mean]},
            },
        )

    mock.get(url__startswith=settings.flood_api_url).mock(side_effect=handler)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("main_river_mean", "chosen", "confirmed"),
    [
        (240.0, None, False),  # larger river close by, user did not choose
        (8.0, None, True),  # nearest cell, nothing much larger close by
        (240.0, MAIN_RIVER_CELL, True),  # user chose the main river
        (240.0, NEAREST_CELL, True),  # user deliberately chose the small stream
    ],
)
async def test_river_confirmed_on_create(client, session_factory, main_river_mean, chosen, confirmed):
    body = {"name": "Town", "lat": 6.91, "lon": 80.08}
    if chosen:
        body |= {"river_lat": chosen[0], "river_lon": chosen[1]}
    with respx.mock as mock:
        _mock_rivers(mock, main_river_mean)
        resp = await client.post("/locations", json=body, headers=ADMIN)

    assert resp.status_code == 201
    assert resp.json()["river_confirmed"] is confirmed
    async with session_factory() as session:
        assert (await session.get(Location, resp.json()["id"])).river_confirmed is confirmed


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("main_river_mean", "hint", "confirmed"),
    [
        (240.0, True, False),  # 30 times larger: hint, and not confirmed (10 times rule)
        (30.0, True, True),  # 3.75 times larger: hint only; still confirmed
        (16.0, False, True),  # 2 times larger, side stream 8 m3/s: neither
    ],
)
async def test_small_stream_hint_on_new_locations(client, main_river_mean, hint, confirmed):
    with respx.mock as mock:
        _mock_rivers(mock, main_river_mean)
        body = (await client.post("/locations", json={"name": "Town", "lat": 6.91, "lon": 80.08}, headers=ADMIN)).json()
    assert body["river_confirmed"] is confirmed
    assert (body["small_stream"] is not None) is hint
    if hint:
        assert body["small_stream"]["message"].startswith("This place may follow a small stream. A larger river is ")
        larger = body["small_stream"]["larger"]
        assert (larger["river_lat"], larger["river_lon"]) == pytest.approx(MAIN_RIVER_CELL)


@pytest.mark.asyncio
@pytest.mark.parametrize("on_map", [True, False])
async def test_an_added_place_is_public_only_when_asked(client, monkeypatch, on_map):
    monkeypatch.setattr(settings, "map_region", "WORLD")
    river = {"river_lat": MAIN_RIVER_CELL[0], "river_lon": MAIN_RIVER_CELL[1]}
    with respx.mock as mock:
        _mock_rivers(mock, 240.0)
        body = {"name": "Town", "lat": 6.91, "lon": 80.08, "on_map": on_map, **river}
        assert (await client.post("/locations", json=body, headers=ADMIN)).status_code == 201
    shown = [loc["name"] for loc in (await client.get("/public/locations")).json()]
    assert shown == (["Town"] if on_map else [])


@pytest.mark.asyncio
async def test_changing_river_confirms_it(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_token", "test-admin-token")
    headers = {"X-Admin-Token": "test-admin-token"}
    with respx.mock as mock:
        _mock_rivers(mock, 240.0)
        loc = (await client.post("/locations", json={"name": "Town", "lat": 6.91, "lon": 80.08}, headers=ADMIN)).json()
        assert loc["river_confirmed"] is False
        resp = await client.patch(
            f"/locations/{loc['id']}/river",
            json={"river_lat": MAIN_RIVER_CELL[0], "river_lon": MAIN_RIVER_CELL[1]},
            headers=headers,
        )

    assert resp.status_code == 200
    assert resp.json()["river_confirmed"] is True
    saved = (await client.get(f"/locations/{loc['id']}", headers=headers)).json()
    assert saved["river_confirmed"] is True


# --- protected location endpoints ---------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(("headers", "expected"), [({}, 401), ({"X-Admin-Token": "wrong"}, 403)])
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/locations"),
        ("POST", "/locations"),
        ("GET", "/locations/{id}"),
        ("PATCH", "/locations/{id}/river"),
        ("DELETE", "/locations/{id}"),
    ],
)
async def test_location_endpoints_need_admin_token(
    client, location_id, session_factory, monkeypatch, method, path, headers, expected
):
    monkeypatch.setattr(settings, "admin_token", "test-admin-token")
    body = {"river_lat": 6.925, "river_lon": 80.075} if method == "PATCH" else None
    resp = await client.request(method, path.format(id=location_id), json=body, headers=headers)

    assert resp.status_code == expected
    assert "Test town" not in resp.text
    async with session_factory() as session:
        loc = await session.get(Location, location_id)
    assert loc is not None and loc.river_lat == 6.975006


@pytest.mark.asyncio
async def test_admin_can_list_and_delete_location_with_its_subscribers(
    client, location_id, session_factory, monkeypatch
):
    monkeypatch.setattr(settings, "admin_token", "test-admin-token")
    headers = {"X-Admin-Token": "test-admin-token"}
    await client.post("/subscribers", json=_email_sub(location_id), headers=ADMIN)

    listed = await client.get("/locations", headers=headers)
    assert [loc["id"] for loc in listed.json()] == [location_id]

    assert (await client.delete(f"/locations/{location_id}", headers=headers)).status_code == 204
    assert (await client.get(f"/locations/{location_id}", headers=headers)).status_code == 404
    async with session_factory() as session:
        assert (await session.execute(select(Subscriber))).scalars().all() == []
