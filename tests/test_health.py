import httpx
import pytest

from app import main


class _Session:
    def __init__(self, works: bool):
        self.works = works

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def execute(self, _):
        if not self.works:
            raise ConnectionRefusedError("postgresql://user:secret@db")


@pytest.mark.asyncio
@pytest.mark.parametrize(("works", "status", "word"), [(True, 200, "ok"), (False, 503, "unavailable")])
async def test_health_fails_when_the_database_is_down(monkeypatch, works, status, word):
    monkeypatch.setattr(main, "SessionLocal", lambda: _Session(works))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == status
    assert resp.json() == {"status": word, "database": word}  # never the error itself
