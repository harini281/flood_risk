"""Who can reach what: visitors, signed-in users and admins, for every endpoint in the app."""

from datetime import timedelta

import pytest
import pytest_asyncio
import respx
from fastapi.routing import APIRoute
from sqlalchemy import func, select

from app.accounts.make_admin import set_admin
from app.config import settings
from app.db_models import (
    AlertSent,
    Location,
    PlaceAlertSent,
    PropertyReport,
    SavedProperty,
    Subscriber,
    User,
    UserPlace,
    utcnow,
)
from app.main import app
from app.routes import accounts, my_properties
from tests.test_accounts import EMAIL, PASSWORD, _signin, _signup, signed_in  # noqa: F401
from tests.test_property import MEMPHIS, mock_all

async_test = pytest.mark.asyncio
ADDRESS = "100 SAMPLE ST, MEMPHIS, TN"
ORIGIN = {"lat": 35.1495, "lon": -90.049, "address": ADDRESS}

# Open to everyone on purpose. A new endpoint that is not on this list must ask for a sign in.
OPEN = {
    ("GET", "/health"),
    ("GET", "/forecast"), ("GET", "/thresholds"), ("GET", "/risk"), ("GET", "/river-candidates"),
    ("GET", "/public/locations"), ("GET", "/public/locations/{location_id}"), ("GET", "/public/prepare"),
    ("GET", "/public/replays"), ("GET", "/public/replays/{flood_id}"), ("GET", "/public/brand"),
    ("GET", "/public/overview"), ("GET", "/public/places/search"), ("GET", "/public/explore"),
    ("POST", "/public/property/find"), ("GET", "/public/property"), ("GET", "/public/monitor"),
    # Signing up and in, and links from emails.
    ("POST", "/auth/signup"), ("POST", "/auth/signin"), ("GET", "/auth/me"), ("GET", "/auth/config"),
    ("POST", "/auth/verify"), ("POST", "/auth/password/forgot"), ("POST", "/auth/password/reset"),
    ("POST", "/auth/telegram"),
    # A secret link is the permission.
    ("DELETE", "/subscribers/unsubscribe/{token}"), ("GET", "/shared-trips/{token}"),
}
ROUTES = sorted(
    (method, route.path) for route in app.routes if isinstance(route, APIRoute) for method in route.methods - {"HEAD"}
)
PRIVATE = [r for r in ROUTES if r not in OPEN]
ADMIN_ONLY = [
    (m, p) for m, p in PRIVATE if p.startswith(("/admin", "/locations", "/subscribers"))
]


def _fill(path: str) -> str:
    for name in ("trip_id", "stop_id", "place_id", "property_id", "report_id", "location_id"):
        path = path.replace(f"{{{name}}}", "1")
    assert "{" not in path, path
    return path


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    for limit in (*accounts.ALL_LIMITS, my_properties.check_limit):
        limit.reset()
    monkeypatch.setattr(settings, "admin_token", "a-server-key-for-tests")


@pytest_asyncio.fixture
async def admin(client, session_factory, signed_in):  # noqa: F811
    """The signed-in user, made an admin on the server."""
    async with session_factory() as db:
        assert await set_admin(db, EMAIL, True) is None
    return signed_in


async def _second_user(client) -> dict[str, str]:
    await _signup(client, email="ben@example.com")
    client.cookies.clear()
    r = await _signin(client, email="ben@example.com")
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def test_the_open_list_has_no_leftovers():
    assert OPEN <= set(ROUTES)


@async_test
@pytest.mark.parametrize(("method", "path"), PRIVATE)
async def test_visitors_are_refused(client, method, path):
    r = await client.request(method, _fill(path))
    assert r.status_code == 401, r.text


@async_test
async def test_signed_in_users_are_not_admins(client, signed_in):  # noqa: F811
    assert ADMIN_ONLY
    for method, path in ADMIN_ONLY:
        r = await client.request(method, _fill(path), headers=signed_in)
        assert r.status_code == 403, (method, path, r.text)
    assert (await client.get("/auth/me")).json()["user"]["is_admin"] is False


@async_test
async def test_an_admin_account_opens_the_dashboard(client, admin):
    assert (await client.get("/auth/me")).json()["user"]["is_admin"] is True
    for path in ("/admin/overview", "/admin/watchlist", "/admin/alerts", "/admin/users", "/admin/jobs"):
        assert (await client.get(path)).status_code == 200, path
    # Changes still need the CSRF token, like every other change.
    assert (await client.delete("/locations/1")).status_code == 403
    assert (await client.delete("/locations/1", headers=admin)).status_code == 404


@async_test
@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/subscribers"), ("POST", "/subscribers"), ("GET", "/admin/telegram/chats")])
async def test_admin_accounts_cannot_read_contacts(client, admin, method, path):
    assert (await client.request(method, path, headers=admin)).status_code == 403


@async_test
async def test_admin_access_ends_at_once_when_removed(client, admin, session_factory):
    async with session_factory() as db:
        assert await set_admin(db, EMAIL, False) is None
    assert (await client.get("/admin/overview")).status_code == 403


@async_test
async def test_nobody_can_sign_up_as_an_admin(client, session_factory):
    await client.post("/auth/signup", json={"email": EMAIL, "password": PASSWORD, "is_admin": True})
    async with session_factory() as db:
        assert (await db.scalar(select(User.is_admin))) is False
        assert "not confirmed" in await set_admin(db, EMAIL, True)
        assert "No account" in await set_admin(db, "nobody@example.com", True)


@async_test
async def test_admin_pages_never_show_emails_or_saved_addresses(client, admin, session_factory, location_id):
    async with session_factory() as db:
        user_id = await db.scalar(select(User.id))
        place = UserPlace(user_id=user_id, label="Grandma house", lat=35.1, lon=-90.0)
        sub = Subscriber(location_id=location_id, channel="email", contact="reader@example.org", unsubscribe_token="t")
        db.add_all([place, sub, SavedProperty(user_id=user_id, address=ADDRESS, lat=35.1, lon=-90.0)])
        await db.flush()
        common = {"level": "High", "risk_date": utcnow().date()}
        db.add_all([
            PlaceAlertSent(place_id=place.id, kind="alert", status="sent", **common),
            AlertSent(subscriber_id=sub.id, location_id=location_id, kind="alert", status="failed", error="x", **common),
            AlertSent(subscriber_id=sub.id, location_id=location_id, kind="test", status="sent"),
            AlertSent(subscriber_id=sub.id, location_id=location_id, kind="alert", status="sent",
                      sent_at=utcnow() - timedelta(days=40), **common),
        ])
        await db.commit()
    pages = {p: await client.get(f"/admin/{p}") for p in ("overview", "watchlist", "alerts", "users")}
    for page in pages.values():
        for private in (EMAIL.lower(), "reader@", "Grandma", "SAMPLE ST"):
            assert private not in page.text

    totals = pages["overview"].json()
    assert totals["locations"]["total"] == 1 and totals["locations"]["levels"]["Not checked"] == 1
    assert totals["users"]["total"] == totals["users"]["admins"] == totals["users"]["signed_in"] == 1
    assert totals["saved"] == {"properties": 1, "reports": 0, "places": 1, "trips": 0}
    days = totals["alerts"]["days"]
    # Tests and alerts older than the chart are not counted.
    assert len(days) == 14 and (days[-1]["sent"], days[-1]["failed"]) == (1, 1)
    assert sum(d["sent"] + d["failed"] for d in days) == 2

    assert pages["watchlist"].json()[0]["subscribers"] == 1
    sources = {(a["source"], a["name"]) for a in pages["alerts"].json()}
    assert sources == {("Saved place", None), ("River", "Test town")}
    [user] = pages["users"].json()["users"]
    assert user["email"] == "a***@example.com" and (user["properties"], user["places"]) == (1, 1)


# --- saved properties ----------------------------------------------------------------------


@async_test
async def test_save_check_again_open_and_remove(client, signed_in, session_factory):  # noqa: F811
    with respx.mock(assert_all_called=False) as mock:
        mock_all(mock)
        saved = await client.post("/me/properties", json=ORIGIN, headers=signed_in)
        assert saved.status_code == 201, saved.text
        assert (await client.post("/me/properties", json=ORIGIN, headers=signed_in)).status_code == 409
        pid = saved.json()["id"]
        public = (await client.get("/public/property", params=MEMPHIS)).json()
        again = await client.post(f"/me/properties/{pid}/reports", headers=signed_in)
        assert again.status_code == 201
    [mine] = (await client.get("/me/properties")).json()
    assert mine["address"] == ADDRESS and len(mine["reports"]) == 2
    assert mine["reports"][0]["id"] == again.json()["id"]  # newest first
    assert mine["reports"][0]["zone"] == "AE" and mine["reports"][0]["score"] == public["exposure"]["value"]
    report = (await client.get(f"/me/properties/{pid}/reports/{again.json()['id']}")).json()
    assert report["result"]["exposure"] == public["exposure"] and report["address"] == ADDRESS

    assert (await client.delete(f"/me/properties/{pid}", headers=signed_in)).status_code == 204
    async with session_factory() as db:
        assert await db.scalar(select(func.count()).select_from(PropertyReport)) == 0


@async_test
async def test_other_people_cannot_see_or_change_your_properties(client, signed_in):  # noqa: F811
    with respx.mock(assert_all_called=False) as mock:
        mock_all(mock)
        saved = (await client.post("/me/properties", json=ORIGIN, headers=signed_in)).json()
    ben = await _second_user(client)
    pid, rid = saved["id"], saved["reports"][0]["id"]
    assert (await client.get("/me/properties")).json() == []
    assert (await client.get(f"/me/properties/{pid}/reports/{rid}")).status_code == 404
    assert (await client.post(f"/me/properties/{pid}/reports", headers=ben)).status_code == 404
    assert (await client.delete(f"/me/properties/{pid}", headers=ben)).status_code == 404


@async_test
async def test_property_limits(client, signed_in, session_factory):  # noqa: F811
    colombo = {**ORIGIN, "lat": 6.91, "lon": 79.86}
    assert (await client.post("/me/properties", json=colombo, headers=signed_in)).status_code == 422
    assert (await client.post("/me/properties", json={**ORIGIN, "address": "  "}, headers=signed_in)).status_code == 422
    assert (await client.post("/me/properties", json=ORIGIN)).status_code == 403  # no CSRF token
    async with session_factory() as db:
        user_id = await db.scalar(select(User.id))
        db.add_all([SavedProperty(user_id=user_id, address="x", lat=35 + i / 10, lon=-90) for i in range(10)])
        await db.flush()
        pid = await db.scalar(select(func.min(SavedProperty.id)))
        db.add_all([PropertyReport(property_id=pid, result={}) for _ in range(10)])
        await db.commit()
    full = await client.post("/me/properties", json=ORIGIN, headers=signed_in)
    assert full.status_code == 409 and "up to 10" in full.json()["detail"]
    with respx.mock(assert_all_called=False) as mock:
        mock_all(mock)
        assert (await client.post(f"/me/properties/{pid}/reports", headers=signed_in)).status_code == 201
    async with session_factory() as db:
        kept = (await db.scalars(select(PropertyReport.id).where(PropertyReport.property_id == pid))).all()
    assert len(kept) == 10 and min(kept) == 2  # the oldest report made room


@async_test
async def test_deleting_the_account_deletes_saved_properties(client, signed_in, session_factory):  # noqa: F811
    async with session_factory() as db:
        user_id = await db.scalar(select(User.id))
        db.add(SavedProperty(user_id=user_id, address=ADDRESS, lat=35.1, lon=-90))
        await db.commit()
    assert (await client.post("/me/delete", json={"password": PASSWORD}, headers=signed_in)).status_code == 200
    async with session_factory() as db:
        assert await db.scalar(select(func.count()).select_from(SavedProperty)) == 0
        assert await db.scalar(select(func.count()).select_from(Location)) == 0
