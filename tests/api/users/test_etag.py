lazy from collections.abc import Callable, Coroutine

lazy from httpx2 import AsyncClient

lazy from app.adapters.database.models import User


async def test_get_user_returns_etag_and_304_on_if_none_match(
    test_client: AsyncClient,
    test_user: User,
    auth_headers: dict[str, str],
) -> None:
    url = f"/api/v1/users/{test_user.id}"
    first = await test_client.get(url, headers=auth_headers)
    assert first.status_code == 200
    assert first.headers["etag"].startswith('"')
    etag = first.headers["etag"]

    cached = await test_client.get(url, headers={**auth_headers, "if-none-match": etag})
    assert cached.status_code == 304
    assert cached.headers["etag"] == etag
    assert cached.content == b""


async def test_get_user_with_wildcard_if_none_match_returns_304(
    test_client: AsyncClient,
    test_user: User,
    auth_headers: dict[str, str],
) -> None:
    url = f"/api/v1/users/{test_user.id}"
    cached = await test_client.get(url, headers={**auth_headers, "if-none-match": "*"})
    assert cached.status_code == 304


async def test_update_user_invalidates_the_etag(
    test_client: AsyncClient,
    test_user: User,
    auth_headers: dict[str, str],
) -> None:
    url = f"/api/v1/users/{test_user.id}"
    first = await test_client.get(url, headers=auth_headers)
    assert first.status_code == 200
    etag = first.headers["etag"]

    updated = await test_client.put(
        url, headers=auth_headers, json={"username": "etaguser"}
    )
    assert updated.status_code == 200

    refreshed = await test_client.get(
        url, headers={**auth_headers, "if-none-match": etag}
    )
    assert refreshed.status_code == 200
    assert refreshed.headers["etag"] != etag


async def test_list_users_returns_etag_and_304_on_if_none_match(
    test_client: AsyncClient,
    create_test_users: Callable[[list[str]], Coroutine[None, None, list[User]]],
    auth_headers: dict[str, str],
) -> None:
    await create_test_users(["etagalice", "etagbob"])
    url = "/api/v1/users?page=1&page_size=10"
    first = await test_client.get(url, headers=auth_headers)
    assert first.status_code == 200
    assert first.headers["etag"].startswith('"')
    etag = first.headers["etag"]

    cached = await test_client.get(url, headers={**auth_headers, "if-none-match": etag})
    assert cached.status_code == 304


async def test_list_users_etag_changes_when_data_changes(
    test_client: AsyncClient,
    create_test_users: Callable[[list[str]], Coroutine[None, None, list[User]]],
    auth_headers: dict[str, str],
) -> None:
    url = "/api/v1/users?page=1&page_size=10"
    first = await test_client.get(url, headers=auth_headers)
    assert first.status_code == 200
    etag = first.headers["etag"]

    await create_test_users(["etagcarol"])

    refreshed = await test_client.get(
        url, headers={**auth_headers, "if-none-match": etag}
    )
    assert refreshed.status_code == 200
    assert refreshed.headers["etag"] != etag
