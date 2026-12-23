"""A small database cache for answers from outside APIs.

Many users asking about the same river cell, place or search cause one call to
Open-Meteo per cache period, not one each. Concurrent requests for the same key in
this process wait for the first one instead of all calling out.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db_models import ApiCache, utcnow

_locks: dict[str, asyncio.Lock] = {}


def _lock(key: str) -> asyncio.Lock:
    if len(_locks) > 5000:
        for k in [k for k, lock in _locks.items() if not lock.locked()]:
            del _locks[k]
    return _locks.setdefault(key, asyncio.Lock())


async def cached(
    db: AsyncSession, key: str, max_age: timedelta, fetch: Callable[[], Awaitable[Any]]
) -> Any:
    """The saved value for key if younger than max_age, else fetch(), save and return it.

    Errors from fetch() are not cached; they reach the caller.
    """
    async with _lock(key):
        row = await db.get(ApiCache, key, populate_existing=True)
        if row is not None and utcnow() - row.fetched_at < max_age:
            return row.value
        value = await fetch()
        now = utcnow()
        await db.execute(
            insert(ApiCache)
            .values(key=key, value=value, fetched_at=now)
            .on_conflict_do_update(index_elements=[ApiCache.key], set_={"value": value, "fetched_at": now})
        )
        await db.commit()
        return value
