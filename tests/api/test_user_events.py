import asyncio
from datetime import UTC, datetime, timedelta
lazy from collections.abc import AsyncIterator

import pytest
from httpx2 import AsyncClient, Timeout

from app.api.dependencies.controllers import _get_users_controller
from app.core.models.users import EventType, UserEvent
from app.main import app
lazy from tests.conftest import TokenFactory


class _FakeUsersController:
    def __init__(self) -> None:
        self.closed = False

    def user_events(self) -> AsyncIterator[UserEvent]:
        async def _events() -> AsyncIterator[UserEvent]:
            try:
                yield UserEvent(event_type=EventType.CREATION)
                await asyncio.Event().wait()
            finally:
                self.closed = True

        return _events()


@pytest.mark.timeout(5.0)
async def test_user_events_propagates_disconnect(
    sse_test_client: AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    users_controller = _FakeUsersController()
    monkeypatch.setitem(
        app.dependency_overrides,
        _get_users_controller,
        lambda: users_controller,
    )

    async with (
        sse_test_client,
        sse_test_client.sse(
            method="GET",
            url="/api/v1/user-events",
            headers=auth_headers,
            timeout=Timeout(read=2.0, connect=1.0, write=1.0, pool=1.0),
        ) as event_source,
    ):
        async for event in event_source:
            assert event.event == "creation"
            break

    assert users_controller.closed


async def test_user_events_requires_authentication(test_client: AsyncClient) -> None:
    response = await test_client.get("/api/v1/user-events")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_user_events_requires_read_scope(
    test_client: AsyncClient,
    make_token: TokenFactory,
) -> None:
    token = make_token(scopes=[])
    response = await test_client.get(
        "/api/v1/user-events",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403


async def test_user_events_requires_token_expiration(
    test_client: AsyncClient,
    make_token: TokenFactory,
) -> None:
    token = make_token(include_expiration=False)
    response = await test_client.get(
        "/api/v1/user-events",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


@pytest.mark.timeout(8.0)
async def test_user_events_stops_at_token_expiration(
    sse_test_client: AsyncClient,
    make_token: TokenFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    users_controller = _FakeUsersController()
    monkeypatch.setitem(
        app.dependency_overrides,
        _get_users_controller,
        lambda: users_controller,
    )
    token = make_token(expires_at=datetime.now(tz=UTC) + timedelta(seconds=3))

    async with (
        sse_test_client,
        sse_test_client.sse(
            method="GET",
            url="/api/v1/user-events",
            headers={"Authorization": f"Bearer {token}"},
            timeout=Timeout(read=5.0, connect=1.0, write=1.0, pool=1.0),
        ) as event_source,
    ):
        assert event_source.response.status_code == 200
        event_iterator = aiter(event_source)
        event = await anext(event_iterator)
        assert event.event == "creation"

        with pytest.raises(StopAsyncIteration):
            await asyncio.wait_for(anext(event_iterator), timeout=4.0)

    assert users_controller.closed
