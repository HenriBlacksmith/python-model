import asyncio
import time
from typing import Annotated, Any
from uuid import uuid4
lazy from collections.abc import AsyncGenerator, AsyncIterable

from fastapi import APIRouter, Depends, HTTPException, Security, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.api import Tags
from app.api.dependencies.auth import get_current_user
from app.api.dependencies.controllers import UsersControllerDepends
from app.core.models.users import UserEvent

router = APIRouter(tags=[Tags.UserEvents])


def _unauthorized_token() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication token.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _get_token_expiration(
    current_user: Annotated[
        dict[str, Any], Security(get_current_user, scopes=["users:read"])
    ],
) -> float:
    token_expiration = current_user.get("exp")
    if isinstance(token_expiration, bool) or not isinstance(
        token_expiration, int | float
    ):
        raise _unauthorized_token()

    if token_expiration <= time.time():
        raise _unauthorized_token()
    return token_expiration


@router.get("/user-events", response_class=EventSourceResponse)
async def get_user_events(
    token_expiration: Annotated[float, Depends(_get_token_expiration)],
    users_controller: UsersControllerDepends,
) -> AsyncIterable[ServerSentEvent]:
    deadline = asyncio.get_running_loop().time() + (token_expiration - time.time())
    event_generator: AsyncGenerator[UserEvent] = users_controller.user_events()
    try:
        while True:
            timeout = asyncio.timeout_at(deadline)
            try:
                async with timeout:
                    event = await anext(event_generator)
            except StopAsyncIteration:
                return
            except TimeoutError:
                if timeout.expired():
                    return
                raise
            if asyncio.get_running_loop().time() >= deadline:
                return
            yield ServerSentEvent(
                data=event.event_type, event=event.event_type, id=str(uuid4())
            )
    finally:
        await event_generator.aclose()
