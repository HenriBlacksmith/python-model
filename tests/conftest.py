import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Protocol
from uuid import uuid4
lazy from collections.abc import AsyncGenerator, Callable, Coroutine, Iterator

import jwt
import pytest
from alembic import command
from alembic.config import Config
from asgi_lifespan import LifespanManager
from cryptography.hazmat.primitives.asymmetric import rsa
from fastmcp.utilities.asgi_transport import StreamingASGITransport
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
lazy from pytest_mock import MockerFixture

from app.adapters.configuration.settings import AppSettings, settings
from app.adapters.logging.audit import AUDIT_LOGGER_NAME
from app.api.dependencies.auth import jwks_client
from app.main import app
lazy from app.adapters.database.models import User


class TokenFactory(Protocol):
    def __call__(
        self,
        scopes: list[str] | None = None,
        expires_at: datetime | None = None,
        audience: str | None = None,
        include_expiration: bool = True,
        subject: str | None = "test-subject",
    ) -> str: ...


AuditRecords = Callable[[str, str], list[logging.LogRecord]]


@pytest.fixture(scope="session")
def release_id() -> str:
    with open("VERSION") as f:
        return f.read().strip()


@pytest.fixture
async def test_client() -> AsyncGenerator[AsyncClient]:
    async with (
        LifespanManager(app) as manager,
        AsyncClient(
            transport=ASGITransport(app=manager.app),
            base_url="http://127.0.0.1:8000",
        ) as client,
    ):
        yield client


@pytest.fixture
async def sse_test_client() -> AsyncGenerator[AsyncClient]:
    async with LifespanManager(app) as manager:
        yield AsyncClient(
            transport=StreamingASGITransport(
                manager.app,
                cancel_on_close=False,
            ),
            base_url="http://127.0.0.1:8000",
        )


@pytest.fixture(scope="session")
async def app_settings() -> AppSettings:
    return AppSettings()


@pytest.fixture(scope="session")
async def database_engine(app_settings: AppSettings) -> AsyncGenerator[AsyncEngine]:
    engine = create_async_engine(app_settings.database.url.unicode_string())
    yield engine
    await engine.dispose()


@pytest.fixture
async def database_session(
    database_engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=database_engine, expire_on_commit=False)


@pytest.fixture(scope="session", autouse=True)
def run_migrations() -> None:
    alembic_cfg = Config(
        f"{Path(__file__).resolve().parent.parent}/alembic.ini",
        toml_file=f"{Path(__file__).resolve().parent.parent}/pyproject.toml",
    )
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")


@pytest.fixture(autouse=True)
async def cleanup_database_after_tests(
    database_session: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[None]:
    yield
    async with database_session() as session:
        await session.execute(delete(User))
        await session.commit()


@pytest.fixture
async def test_user(database_session: async_sessionmaker[AsyncSession]) -> User:
    user = User(id=uuid4(), name="testuser")
    async with database_session() as session:
        session.add(user)
        await session.commit()
        await session.refresh(user)
    return user


@pytest.fixture
async def create_test_users(
    database_session: async_sessionmaker[AsyncSession],
) -> Callable[[list[str]], Coroutine[None, None, list[User]]]:
    async def _create_users(usernames: list[str]) -> list[User]:
        users = [User(id=uuid4(), name=name) for name in usernames]
        async with database_session() as session:
            session.add_all(users)
            await session.commit()
            for user in users:
                await session.refresh(user)
        return users

    return _create_users


@pytest.fixture(scope="session")
def rsa_private_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(autouse=True)
def mock_jwks_client(
    rsa_private_key: rsa.RSAPrivateKey,
    mocker: MockerFixture,
    request: pytest.FixtureRequest,
) -> None:
    if request.node.get_closest_marker("hydra_integration") is not None:
        return
    signing_key = SimpleNamespace(key=rsa_private_key.public_key())
    mocker.patch.object(
        jwks_client,
        "get_signing_key_from_jwt",
        return_value=signing_key,
    )


@pytest.fixture
def make_token(rsa_private_key: rsa.RSAPrivateKey) -> TokenFactory:
    def _make_token(
        scopes: list[str] | None = None,
        expires_at: datetime | None = None,
        audience: str | None = None,
        include_expiration: bool = True,
        subject: str | None = "test-subject",
    ) -> str:
        now = datetime.now(tz=UTC)
        claims: dict[str, Any] = {
            "scp": scopes if scopes is not None else ["users:read", "users:write"],
            "iss": str(settings.auth.issuer),
            "aud": audience if audience is not None else settings.auth.audience,
            "iat": now,
        }
        if subject is not None:
            claims["sub"] = subject
        if include_expiration:
            claims["exp"] = (
                expires_at if expires_at is not None else now + timedelta(minutes=5)
            )
        return jwt.encode(claims, rsa_private_key, algorithm="RS256")

    return _make_token


@pytest.fixture
def audit_records(caplog: pytest.LogCaptureFixture) -> Iterator[AuditRecords]:
    """Return the audit log records matching an HTTP method and path.

    The capture handler is attached directly to the audit logger with
    propagation temporarily disabled, otherwise each record would be
    captured twice: once here, once through the root logger where pytest
    also attaches its capture handler.
    """
    caplog.set_level(level=logging.INFO, logger=AUDIT_LOGGER_NAME)
    logger = logging.getLogger(AUDIT_LOGGER_NAME)
    # The OTLP auto-configuration may silence loggers globally: restore them.
    logging.disable(level=logging.NOTSET)
    logger.disabled = False
    previous_propagate = logger.propagate
    logger.propagate = False
    logger.addHandler(caplog.handler)

    def _find(method: str, path: str) -> list[logging.LogRecord]:
        return [
            record
            for record in caplog.records
            if record.name == AUDIT_LOGGER_NAME
            and record.__dict__.get("http_request_method") == method.upper()
            and record.__dict__.get("url_path") == path
        ]

    try:
        yield _find
    finally:
        logger.removeHandler(caplog.handler)
        logger.propagate = previous_propagate


@pytest.fixture
def auth_headers(make_token: TokenFactory) -> dict[str, str]:
    token = make_token()
    return {"Authorization": f"Bearer {token}"}
