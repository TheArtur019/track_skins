import asyncio
from types import SimpleNamespace

import src.main as main
from src.api.dependencies import get_http_client


async def test_root_returns_ok(client):
    response = await client.get("/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_health_returns_ok(client):
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_openapi_contains_project_routes(client):
    response = await client.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/health" in paths
    assert "/auth/register" in paths
    assert "/auth/login" in paths
    assert "/auth/me" in paths
    assert "/items/track" in paths
    assert "/items" in paths


async def test_get_http_client_returns_app_state_client():
    expected_client = object()
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(http_client=expected_client),
        )
    )

    assert await get_http_client(request) is expected_client


async def test_lifespan_starts_and_stops_background_tasks(monkeypatch):
    events: list[str] = []

    class FakeHttpClient:
        async def aclose(self) -> None:
            events.append("http_client_closed")

    class FakeBot:
        pass

    async def fake_start_polling(_bot) -> None:
        events.append("polling_started")
        await asyncio.Event().wait()

    async def fake_worker_loop(_bot, _client) -> None:
        events.append("worker_started")
        await asyncio.Event().wait()

    def fake_http_client() -> FakeHttpClient:
        return FakeHttpClient()

    monkeypatch.setattr(main, "Bot", lambda _token: FakeBot())
    monkeypatch.setattr(
        main,
        "dp",
        SimpleNamespace(start_polling=fake_start_polling),
    )
    monkeypatch.setattr(main, "worker_loop", fake_worker_loop)
    monkeypatch.setattr(
        main,
        "httpx",
        SimpleNamespace(AsyncClient=fake_http_client),
    )

    async with main.lifespan(main.app):
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert events == ["polling_started", "worker_started"]
        assert isinstance(main.app.state.http_client, FakeHttpClient)

    assert events == [
        "polling_started",
        "worker_started",
        "http_client_closed",
    ]
