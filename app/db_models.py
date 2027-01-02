from datetime import UTC, date, datetime

from geoalchemy2 import Geography
from geoalchemy2.elements import WKTElement
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(UTC)


def geog_point(lat: float, lon: float) -> WKTElement:
    """PostGIS geography point. Note WKT order is longitude first."""
    return WKTElement(f"POINT({lon} {lat})", srid=4326)


class FloodThreshold(Base):
    """Gumbel return levels for one flood-model grid cell."""

    __tablename__ = "flood_thresholds"
    __table_args__ = (UniqueConstraint("river_lat", "river_lon", name="uq_flood_thresholds_point"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    river_lat: Mapped[float] = mapped_column(Float, nullable=False)
    river_lon: Mapped[float] = mapped_column(Float, nullable=False)
    level_2y: Mapped[float] = mapped_column(Float, nullable=False)
    level_5y: Mapped[float] = mapped_column(Float, nullable=False)
    level_20y: Mapped[float] = mapped_column(Float, nullable=False)
    gumbel_loc: Mapped[float] = mapped_column(Float, nullable=False)
    gumbel_scale: Mapped[float] = mapped_column(Float, nullable=False)
    years_used: Mapped[int] = mapped_column(Integer, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Location(Base):
    """A place someone watches, and the river grid cell chosen to represent it."""

    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    requested_lat: Mapped[float] = mapped_column(Float, nullable=False)
    requested_lon: Mapped[float] = mapped_column(Float, nullable=False)
    requested_point = mapped_column(Geography(geometry_type="POINT", srid=4326), nullable=False)
    river_lat: Mapped[float] = mapped_column(Float, nullable=False)
    river_lon: Mapped[float] = mapped_column(Float, nullable=False)
    river_point = mapped_column(Geography(geometry_type="POINT", srid=4326), nullable=False)
    # False when the nearest cell was used automatically although a much larger river is close by.
    river_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # "pilot" for places people asked to watch; "showcase" for well known rivers shown
    # on the public map (app/showcase.py). Showcase places get no special alert rules.
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="pilot", server_default="pilot")
    river_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    continent: Mapped[str | None] = mapped_column(String(30), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Subscriber(Base):
    """Someone who wants alerts for a location on one channel."""

    __tablename__ = "subscribers"
    __table_args__ = (
        UniqueConstraint("location_id", "channel", "contact", name="uq_subscribers_location_channel_contact"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(20), nullable=False)  # "telegram" or "email"
    contact: Mapped[str] = mapped_column(String(320), nullable=False)  # chat id or email address
    language: Mapped[str] = mapped_column(String(2), nullable=False, default="en")  # en, ta, si
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    unsubscribe_token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AlertSent(Base):
    """One message we tried to send to a subscriber."""

    __tablename__ = "alerts_sent"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subscriber_id: Mapped[int] = mapped_column(
        ForeignKey("subscribers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    level: Mapped[str | None] = mapped_column(String(20))  # empty for test messages
    risk_date: Mapped[date | None] = mapped_column(Date)  # empty for test messages
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # "alert", "all_clear" or "test"
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # "sent" or "failed"
    error: Mapped[str | None] = mapped_column(String)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    # Lowest level seen after this message, so a new rise is noticed. Empty while it has not fallen.
    lowest_since: Mapped[str | None] = mapped_column(String(20))


class JobRun(Base):
    """One run of a background job, scheduled or started by an admin."""

    __tablename__ = "job_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_name: Mapped[str] = mapped_column(String(50), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # "running", "success", "partial" (some parts failed), "failed" or "skipped_locked"
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    summary: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(String)


class LocationRisk(Base):
    """The latest risk score of a location, saved by each alert check."""

    __tablename__ = "location_risk"

    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True
    )
    level: Mapped[str] = mapped_column(String(20), nullable=False)  # Low, Elevated, High, Severe
    risk_date: Mapped[date] = mapped_column(Date, nullable=False)
    scored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TelegramChat(Base):
    """A chat that has written to the bot, filled in by the bot worker.

    The admin endpoint reads this instead of calling getUpdates, because only one
    process may read the bot's updates.
    """

    __tablename__ = "telegram_chats"

    chat_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_text: Mapped[str | None] = mapped_column(String(200))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class BotState(Base):
    """Small values kept across restarts: the bot's next update offset, and rivers an admin removed."""

    __tablename__ = "bot_state"

    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[int] = mapped_column(BigInteger, nullable=False)


class RiskSnapshot(Base):
    """One alert check's 7 day forecast for a confirmed location, for the public dashboard.

    Saved on every check, so page views never call the forecast API. The flood levels
    are copied in, so a snapshot shows exactly what the forecast was compared against.
    `days` holds, per day: date, p2, p5, p20, level, closest_approach_pct and the
    ensemble's discharge mean, max, p25 and p75 (m³/s).
    """

    __tablename__ = "risk_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    highest_level: Mapped[str] = mapped_column(String(20), nullable=False)
    highest_level_date: Mapped[date] = mapped_column(Date, nullable=False)
    level_2y: Mapped[float] = mapped_column(Float, nullable=False)
    level_5y: Mapped[float] = mapped_column(Float, nullable=False)
    level_20y: Mapped[float] = mapped_column(Float, nullable=False)
    days: Mapped[list] = mapped_column(JSONB, nullable=False)
    # Past and forecast rain and river flow for the hydrograph, plus the nearby river
    # cells (see app.services.series). None when they could not be fetched.
    series: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


# --- accounts -------------------------------------------------------------------------


class User(Base):
    """A dashboard account. Only what is needed: email, password hash, verification, Telegram link."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)  # stored lower case
    password_hash: Mapped[str] = mapped_column(String(200), nullable=False)  # argon2id
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The Telegram chat linked through the bot, for trip alerts. One account per chat.
    telegram_chat_id: Mapped[str | None] = mapped_column(String(32), unique=True)
    # May open the admin dashboard. Set only on the server, with app/accounts/make_admin.py.
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class UserSession(Base):
    """A signed-in browser. The cookie holds a random token; only its SHA-256 is stored."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserToken(Base):
    """A single-use code: verify an email, reset a password, or link Telegram.

    Only the code's SHA-256 is stored. It works once, until expires_at.
    """

    __tablename__ = "user_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)  # verify_email, reset_password, link_telegram
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# --- trips ------------------------------------------------------------------------------


class Trip(Base):
    """A signed-in user's trip. Private to its owner."""

    __tablename__ = "trips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Telegram alerts while the trip is on, if the owner has linked Telegram.
    alerts_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    # Planner trips (v2) have a travel window and check the rivers along the route.
    # Older trips leave these empty and keep one river per stop.
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    travel_mode: Mapped[str | None] = mapped_column(String(20))  # car, bus_train, walking, bike
    travelers: Mapped[list | None] = mapped_column(JSONB)  # e.g. ["adults", "children"]
    alert_level: Mapped[str | None] = mapped_column(String(20))  # Elevated, High or Severe
    # A regular trip (a daily commute) always looks at the next 7 days.
    regular: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # Read-only share link: only a hash of the token is kept, and it expires.
    share_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    share_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TripStop(Base):
    """One place on a trip, with its dates and the river grid cell it follows."""

    __tablename__ = "trip_stops"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    region: Mapped[str | None] = mapped_column(String(200))  # e.g. "Western Province"
    country: Mapped[str | None] = mapped_column(String(100))
    country_code: Mapped[str | None] = mapped_column(String(2))
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    arrive: Mapped[date] = mapped_column(Date, nullable=False)
    leave: Mapped[date] = mapped_column(Date, nullable=False)
    river_lat: Mapped[float] = mapped_column(Float, nullable=False)
    river_lon: Mapped[float] = mapped_column(Float, nullable=False)
    # The nearby river cells, by recent flow, and the "larger river nearby" warning.
    river_candidates: Mapped[list] = mapped_column(JSONB, nullable=False)
    river_warning: Mapped[str | None] = mapped_column(String)


class TripAlertSent(Base):
    """One trip alert we tried to send, per stop, for the send rules."""

    __tablename__ = "trip_alerts_sent"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    # Empty for planner trips, whose alerts cover the whole route.
    stop_id: Mapped[int | None] = mapped_column(ForeignKey("trip_stops.id", ondelete="CASCADE"), index=True)
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    risk_date: Mapped[date] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # "alert" or "all_clear"
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # "sent" or "failed"
    error: Mapped[str | None] = mapped_column(String)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    # Lowest level seen after this message, so a new rise is noticed. Empty while it has not fallen.
    lowest_since: Mapped[str | None] = mapped_column(String(20))


class UserPlace(Base):
    """A place a signed-in user saved ("Home", "Work"). Private to its owner.

    The position is rounded to 2 decimal places (about 1 km) before it is stored, so a
    saved place never pins down an exact address.
    """

    __tablename__ = "user_places"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(60), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    # The river cell chosen in the explorer; None means the nearest cell.
    river_lat: Mapped[float | None] = mapped_column(Float)
    river_lon: Mapped[float | None] = mapped_column(Float)
    # Telegram alerts for this place, if the owner has linked Telegram.
    alerts_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class PlaceAlertSent(Base):
    """One saved-place alert we tried to send, for the send rules."""

    __tablename__ = "place_alerts_sent"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    place_id: Mapped[int] = mapped_column(ForeignKey("user_places.id", ondelete="CASCADE"), nullable=False, index=True)
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    risk_date: Mapped[date] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # "alert", "all_clear" or "test"
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # "sent" or "failed"
    error: Mapped[str | None] = mapped_column(String)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    # Lowest level seen after this message, so a new rise is noticed. Empty while it has not fallen.
    lowest_since: Mapped[str | None] = mapped_column(String(20))


class SavedProperty(Base):
    """A US property a signed-in user saved. Private to its owner, address included."""

    __tablename__ = "saved_properties"
    __table_args__ = (UniqueConstraint("user_id", "lat", "lon", name="uq_saved_properties_user_point"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    address: Mapped[str] = mapped_column(String(200), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class PropertyReport(Base):
    """One property check, kept as it was that day. `result` is what /public/property returned."""

    __tablename__ = "property_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("saved_properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    score: Mapped[int | None] = mapped_column(Integer)
    band: Mapped[str | None] = mapped_column(String(40))
    zone: Mapped[str | None] = mapped_column(String(40))
    result: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ApiCache(Base):
    """Cached answers from outside APIs, so many users never cause many calls.

    Keys start with their kind: geocode:, candidates:, risk:, rain:, history:.
    """

    __tablename__ = "api_cache"

    key: Mapped[str] = mapped_column(String(300), primary_key=True)
    value: Mapped[dict | list] = mapped_column(JSONB, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
