import asyncio
from contextlib import asynccontextmanager, suppress
from typing import Annotated, TypedDict
lazy from collections.abc import AsyncGenerator

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.adapters.configuration.settings import settings
from app.adapters.database.adapter import DatastoreAdapter


class DatabaseState(TypedDict):
    healthy: bool
    schema_revision: str


@asynccontextmanager
async def engine_lifespan() -> AsyncGenerator[AsyncEngine]:
    """Create the database engine for the whole application lifetime."""
    engine = create_async_engine(
        settings.database.url.unicode_string(),
        connect_args={},
        pool_pre_ping=True,
        pool_recycle=settings.database.pool_recycle,
        pool_size=settings.database.pool_size,
    )
    try:
        yield engine
    finally:
        await engine.dispose()


@asynccontextmanager
async def session_factory_lifespan(
    engine: Annotated[AsyncEngine, Depends(engine_lifespan, scope="lifespan")],
) -> AsyncGenerator[async_sessionmaker[AsyncSession]]:
    """Create the session factory for the whole application lifetime."""
    yield async_sessionmaker(
        bind=engine,
        expire_on_commit=True,
    )


async def _check_database(
    session_factory: async_sessionmaker[AsyncSession], database: DatabaseState
) -> None:
    try:
        async with session_factory() as session:
            result = await session.execute(
                text("SELECT version_num FROM alembic_version")
            )
        database["schema_revision"] = result.scalar_one()
        database["healthy"] = True
    except SQLAlchemyError:
        database["schema_revision"] = ""
        database["healthy"] = False


async def _database_check(
    session_factory: async_sessionmaker[AsyncSession], database: DatabaseState
) -> None:
    while True:
        await asyncio.sleep(delay=5)
        await _check_database(session_factory=session_factory, database=database)


@asynccontextmanager
async def database_state_lifespan(
    session_factory: Annotated[
        async_sessionmaker[AsyncSession],
        Depends(session_factory_lifespan, scope="lifespan"),
    ],
) -> AsyncGenerator[DatabaseState]:
    """Monitor the database health for the whole application lifetime."""
    database = DatabaseState(healthy=False, schema_revision="")
    await _check_database(session_factory, database)
    database_check_task = asyncio.create_task(
        _database_check(
            session_factory=session_factory,
            database=database,
        )
    )
    try:
        yield database
    finally:
        database_check_task.cancel()
        with suppress(asyncio.CancelledError):
            await database_check_task


async def _get_session(
    session_factory: Annotated[
        async_sessionmaker[AsyncSession],
        Depends(session_factory_lifespan, scope="lifespan"),
    ],
) -> AsyncGenerator[AsyncSession]:
    async with session_factory() as session:
        yield session


DatabaseSessionDepends = Annotated[AsyncSession, Depends(_get_session)]


def get_database_adapter(session: DatabaseSessionDepends) -> DatastoreAdapter:
    return DatastoreAdapter(session=session)


DatabaseAdapterDepends = Annotated[DatastoreAdapter, Depends(get_database_adapter)]

DatabaseStateDepends = Annotated[
    DatabaseState,
    Depends(database_state_lifespan, scope="lifespan"),
]
