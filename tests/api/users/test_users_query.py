from datetime import datetime
from unittest.mock import ANY
lazy from collections.abc import Callable, Coroutine

import pytest
from sqlalchemy import text
lazy from httpx2 import AsyncClient
lazy from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

lazy from app.adapters.database.models import User
lazy from tests.conftest import AuditRecords


@pytest.mark.parametrize(
    "query",
    [
        "page=1&page_size=10",
        "page=1",
    ],
)
async def test_successful_user_list_no_user(
    test_client: AsyncClient,
    auth_headers: dict[str, str],
    query: str,
    audit_records: AuditRecords,
) -> None:
    response = await test_client.get(f"/api/v1/users?{query}", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {
        "pageSize": 10,
        "page": 1,
        "total": 0,
        "data": [],
        "links": {
            "self": "http://blacksmith.local/api/v1/users?page=1&page_size=10",
            "first": "http://blacksmith.local/api/v1/users?page=1&page_size=10",
            "last": "http://blacksmith.local/api/v1/users?page=1&page_size=10",
            "prev": None,
            "next": None,
        },
    }
    assert response.headers["content-type"] == "application/json"
    records = audit_records("GET", "/api/v1/users")
    assert len(records) == 1
    assert records[0].http_response_status_code == 200  # ty: ignore[missing-attribute]


async def test_user_list_page_beyond_last_returns_empty_page_with_valid_links(
    test_client: AsyncClient,
    auth_headers: dict[str, str],
    create_test_users: Callable[[list[str]], Coroutine[None, None, list[User]]],
) -> None:
    await create_test_users(["amy", "bob", "carl"])

    response = await test_client.get(
        "/api/v1/users?page=99&page_size=2",
        headers=auth_headers,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["pageSize"] == 2
    assert result["page"] == 99
    assert result["total"] == 3
    assert result["data"] == []
    assert result["links"] == {
        "self": "http://blacksmith.local/api/v1/users?page=99&page_size=2",
        "first": "http://blacksmith.local/api/v1/users?page=1&page_size=2",
        "last": "http://blacksmith.local/api/v1/users?page=2&page_size=2",
        "prev": "http://blacksmith.local/api/v1/users?page=2&page_size=2",
        "next": None,
    }


@pytest.mark.parametrize(
    ("page_size", "expected_status"),
    [
        (50, 200),
        (51, 400),
    ],
)
async def test_user_list_page_size_limit(
    test_client: AsyncClient,
    auth_headers: dict[str, str],
    page_size: int,
    expected_status: int,
) -> None:
    response = await test_client.get(
        f"/api/v1/users?page=1&page_size={page_size}",
        headers=auth_headers,
    )

    assert response.status_code == expected_status
    if expected_status == 200:
        assert response.json()["pageSize"] == 50
    else:
        assert response.json() == {
            "status": 400,
            "title": "The request was invalid.",
            "type": "about:blank",
            "instance": "/api/v1/users",
            "errors": [
                {
                    "detail": "Input should be less than or equal to 50",
                    "pointer": "#/page_size",
                },
            ],
        }


async def test_user_list_filters_username_case_insensitively(
    test_client: AsyncClient,
    auth_headers: dict[str, str],
    create_test_users: Callable[[list[str]], Coroutine[None, None, list[User]]],
) -> None:
    await create_test_users(["amy", "bob", "bobby", "carl"])

    response = await test_client.get(
        "/api/v1/users?page=1&page_size=10&username=BO",
        headers=auth_headers,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["total"] == 2
    assert [user["username"] for user in result["data"]] == ["bob", "bobby"]
    assert result["links"] == {
        "self": "http://blacksmith.local/api/v1/users?page=1&page_size=10&username=BO",
        "first": "http://blacksmith.local/api/v1/users?page=1&page_size=10&username=BO",
        "last": "http://blacksmith.local/api/v1/users?page=1&page_size=10&username=BO",
        "prev": None,
        "next": None,
    }


async def test_user_list_sorts_by_creation_date_and_preserves_links(
    test_client: AsyncClient,
    auth_headers: dict[str, str],
    create_test_users: Callable[[list[str]], Coroutine[None, None, list[User]]],
    database_session: async_sessionmaker[AsyncSession],
) -> None:
    usernames = ["amy", "bob", "carl"]
    await create_test_users(usernames)
    created_at = {
        "amy": datetime.fromisoformat("2020-01-01"),
        "bob": datetime.fromisoformat("2021-01-01"),
        "carl": datetime.fromisoformat("2022-01-01"),
    }
    async with database_session() as session:
        for username, timestamp in created_at.items():
            await session.execute(
                text("UPDATE users SET created_at = :created_at WHERE name = :name"),
                {"created_at": timestamp, "name": username},
            )
        await session.commit()

    response = await test_client.get(
        "/api/v1/users?page=1&page_size=2&sort_by=created_at&sort_order=desc",
        headers=auth_headers,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["total"] == 3
    assert [user["username"] for user in result["data"]] == ["carl", "bob"]
    assert result["links"]["next"] == (
        "http://blacksmith.local/api/v1/users?page=2&page_size=2"
        "&sort_by=created_at&sort_order=desc"
    )


@pytest.mark.parametrize(
    "query",
    [
        "page=1&page_size=10",
        "page=1",
    ],
)
async def test_successful_user_list_multiple_users_one_page(
    test_client: AsyncClient,
    auth_headers: dict[str, str],
    query: str,
    create_test_users: Callable[[list[str]], Coroutine[None, None, list[User]]],
    audit_records: AuditRecords,
) -> None:
    await create_test_users(["amy", "bob", "carl", "dave", "eddie", "fiona", "gayle"])

    response = await test_client.get(f"/api/v1/users?{query}", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {
        "pageSize": 10,
        "page": 1,
        "total": 7,
        "data": [
            {
                "username": "amy",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
            {
                "username": "bob",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
            {
                "username": "carl",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
            {
                "username": "dave",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
            {
                "username": "eddie",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
            {
                "username": "fiona",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
            {
                "username": "gayle",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
        ],
        "links": {
            "self": "http://blacksmith.local/api/v1/users?page=1&page_size=10",
            "first": "http://blacksmith.local/api/v1/users?page=1&page_size=10",
            "last": "http://blacksmith.local/api/v1/users?page=1&page_size=10",
            "prev": None,
            "next": None,
        },
    }
    assert response.headers["content-type"] == "application/json"
    records = audit_records("GET", "/api/v1/users")
    assert len(records) == 1
    assert records[0].http_response_status_code == 200  # ty: ignore[missing-attribute]


async def test_successful_user_list_multiple_users_two_pages(
    test_client: AsyncClient,
    auth_headers: dict[str, str],
    create_test_users: Callable[[list[str]], Coroutine[None, None, list[User]]],
    audit_records: AuditRecords,
) -> None:
    await create_test_users(["amy", "bob", "carl", "dave", "eddie", "fiona", "gayle"])

    response = await test_client.get(
        "/api/v1/users?page=1&page_size=5", headers=auth_headers
    )

    assert response.status_code == 200
    assert response.json() == {
        "pageSize": 5,
        "page": 1,
        "total": 7,
        "data": [
            {
                "username": "amy",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
            {
                "username": "bob",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
            {
                "username": "carl",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
            {
                "username": "dave",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
            {
                "username": "eddie",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
        ],
        "links": {
            "self": "http://blacksmith.local/api/v1/users?page=1&page_size=5",
            "first": "http://blacksmith.local/api/v1/users?page=1&page_size=5",
            "last": "http://blacksmith.local/api/v1/users?page=2&page_size=5",
            "prev": None,
            "next": "http://blacksmith.local/api/v1/users?page=2&page_size=5",
        },
    }
    assert response.headers["content-type"] == "application/json"

    response = await test_client.get(
        "/api/v1/users?page=2&page_size=5", headers=auth_headers
    )

    assert response.status_code == 200
    assert response.json() == {
        "pageSize": 5,
        "page": 2,
        "total": 7,
        "data": [
            {
                "username": "fiona",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
            {
                "username": "gayle",
                "userId": ANY,
                "createdAt": ANY,
                "updatedAt": ANY,
            },
        ],
        "links": {
            "self": "http://blacksmith.local/api/v1/users?page=2&page_size=5",
            "first": "http://blacksmith.local/api/v1/users?page=1&page_size=5",
            "last": "http://blacksmith.local/api/v1/users?page=2&page_size=5",
            "prev": "http://blacksmith.local/api/v1/users?page=1&page_size=5",
            "next": None,
        },
    }
    assert response.headers["content-type"] == "application/json"
    records = audit_records("GET", "/api/v1/users")
    assert len(records) == 2
    assert records[0].http_response_status_code == 200  # ty: ignore[missing-attribute]
    assert records[1].http_response_status_code == 200  # ty: ignore[missing-attribute]


async def test_last_page_link_for_exact_page_multiple(
    test_client: AsyncClient,
    auth_headers: dict[str, str],
    create_test_users: Callable[[list[str]], Coroutine[None, None, list[User]]],
) -> None:
    await create_test_users(
        [
            "usera",
            "userb",
            "userc",
            "userd",
            "usere",
            "userf",
            "userg",
            "userh",
            "useri",
            "userj",
        ]
    )

    response = await test_client.get(
        "/api/v1/users?page=2&page_size=5",
        headers=auth_headers,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["total"] == 10
    assert len(result["data"]) == 5
    assert result["links"] == {
        "self": "http://blacksmith.local/api/v1/users?page=2&page_size=5",
        "first": "http://blacksmith.local/api/v1/users?page=1&page_size=5",
        "last": "http://blacksmith.local/api/v1/users?page=2&page_size=5",
        "prev": "http://blacksmith.local/api/v1/users?page=1&page_size=5",
        "next": None,
    }
