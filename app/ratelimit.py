"""A small in-memory rate limit for the public endpoints, per client address.

It is per API process, which is enough for one container. Behind a proxy every visitor
shares the proxy's address, so put the limit in the proxy instead.
"""

import time
from collections import deque

from fastapi import HTTPException, Request


class RateLimit:
    """At most `limit` requests from one client address in any `window` seconds."""

    def __init__(self, limit: int, window: float = 60.0, clock=time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._seen: dict[str, deque[float]] = {}

    def reset(self) -> None:
        self._seen.clear()

    def check(self, client: str) -> float | None:
        """None if the request may go ahead, else the seconds until it may."""
        now = self.clock()
        seen = self._seen.setdefault(client, deque())
        while seen and now - seen[0] >= self.window:
            seen.popleft()
        if len(seen) >= self.limit:
            return self.window - (now - seen[0])
        seen.append(now)
        # Drop idle clients now and then, so the table cannot grow without bound.
        if len(self._seen) > 10_000:
            for key in [k for k, v in self._seen.items() if not v]:
                del self._seen[key]
        return None

    async def __call__(self, request: Request) -> None:
        """FastAPI dependency: 429 with Retry-After when over the limit."""
        client = request.client.host if request.client else "unknown"
        wait = self.check(client)
        if wait is not None:
            raise HTTPException(
                status_code=429,
                detail="Too many requests; please slow down",
                headers={"Retry-After": str(max(1, int(wait + 0.999)))},
            )
