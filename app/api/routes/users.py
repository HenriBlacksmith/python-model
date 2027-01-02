from typing import Annotated
lazy from uuid import UUID

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
    Response,
    Security,
    status,
)

from app.api import Tags
from app.api.etags import compute_etag, if_none_match_matches
from app.api.models.errors import (
    APIErrorResponse,
    APIUnhandledErrorResponse,
    APIValidationErrorResponse,
)
from app.api.models.pagination import (
    PaginatedResponse,
    PaginationQueryParameters,
)
from app.api.models.users import UserRequest, UserResponse
from app.core.errors import UsernameAlreadyInUseError, UserNotFoundError
lazy from app.api.dependencies.auth import get_current_user
lazy from app.api.dependencies.controllers import UsersControllerDepends

router = APIRouter(tags=[Tags.Users])

_VALIDATION_ERROR_RESPONSE = {
    "content": {
        "application/problem+json": {
            "schema": APIValidationErrorResponse.model_json_schema(),
        },
    },
    "description": "The request was invalid.",
}

_NOT_MODIFIED_RESPONSE = {
    "description": "The resource has not been modified since the last request.",
}

_NOT_FOUND_RESPONSE = {
    "content": {
        "application/problem+json": {
            "schema": APIErrorResponse.model_json_schema(),
        },
    },
    "description": "User not found.",
}

_CONFLICT_RESPONSE = {
    "content": {
        "application/problem+json": {
            "schema": APIErrorResponse.model_json_schema(),
        },
    },
    "description": "The requested username is already in use.",
}

_UNHANDLED_ERROR_RESPONSE = {
    "content": {
        "application/problem+json": {
            "schema": APIUnhandledErrorResponse.model_json_schema(),
        },
    },
    "description": "An unexpected error occurred.",
}

_UNAUTHORIZED_RESPONSE = {
    "content": {
        "application/problem+json": {
            "schema": APIErrorResponse.model_json_schema(),
        },
    },
    "description": "Missing or invalid authentication token.",
}

_FORBIDDEN_RESPONSE = {
    "content": {
        "application/problem+json": {
            "schema": APIErrorResponse.model_json_schema(),
        },
    },
    "description": "The access token does not have the required scopes.",
}


@router.post(
    "/users",
    dependencies=[Security(get_current_user, scopes=["users:write"])],
    status_code=status.HTTP_201_CREATED,
    responses={
        401: _UNAUTHORIZED_RESPONSE,
        403: _FORBIDDEN_RESPONSE,
        400: _VALIDATION_ERROR_RESPONSE,
        500: _UNHANDLED_ERROR_RESPONSE,
    },
)
async def create_user(
    users_controller: UsersControllerDepends, user_request: UserRequest
) -> UserResponse:
    """
    Create a new user in the system.
    """
    try:
        user = await users_controller.create_user(user_request.username)
    except UsernameAlreadyInUseError as err:
        raise HTTPException(status_code=409, detail=err.message) from err
    return UserResponse.from_core_model(user)


@router.get(
    "/users/{user_id}",
    dependencies=[Security(get_current_user, scopes=["users:read"])],
    response_model=None,
    responses={
        304: _NOT_MODIFIED_RESPONSE,
        401: _UNAUTHORIZED_RESPONSE,
        403: _FORBIDDEN_RESPONSE,
        404: _NOT_FOUND_RESPONSE,
        409: _CONFLICT_RESPONSE,
        500: _UNHANDLED_ERROR_RESPONSE,
    },
)
async def get_user(
    request: Request,
    users_controller: UsersControllerDepends,
    user_id: UUID,
    response: Response,
) -> UserResponse | Response:
    """
    Get a user by ID.

    Supports conditional requests: a request with an If-None-Match header
    matching the current ETag returns an empty 304 response.
    """
    try:
        user = await users_controller.get_user(user_id)
    except UserNotFoundError as err:
        raise HTTPException(status_code=404, detail=err.message) from err
    user_response = UserResponse.from_core_model(user)
    etag = compute_etag(user_response.model_dump_json())
    response.headers["ETag"] = etag
    if if_none_match_matches(request.headers.get("if-none-match"), etag):
        return Response(
            status_code=status.HTTP_304_NOT_MODIFIED, headers={"ETag": etag}
        )
    return user_response


@router.get(
    "/users",
    dependencies=[Security(get_current_user, scopes=["users:read"])],
    response_model=None,
    responses={
        304: _NOT_MODIFIED_RESPONSE,
        401: _UNAUTHORIZED_RESPONSE,
        403: _FORBIDDEN_RESPONSE,
        500: _UNHANDLED_ERROR_RESPONSE,
    },
)
async def list_users(
    request: Request,
    users_controller: UsersControllerDepends,
    pagination_query: Annotated[PaginationQueryParameters, Query()],
    response: Response,
) -> PaginatedResponse[UserResponse] | Response:
    """
    List users with pagination.

    Supports conditional requests: a request with an If-None-Match header
    matching the current ETag returns an empty 304 response.
    """
    users, total = await users_controller.list_users(
        pagination_query.page,
        pagination_query.page_size,
        pagination_query.username,
        pagination_query.sort_by,
        pagination_query.sort_order,
    )
    page = PaginatedResponse.build(
        path="api/v1/users",
        page_size=pagination_query.page_size,
        page=pagination_query.page,
        total=total,
        data=[UserResponse.from_core_model(user) for user in users],
        username=pagination_query.username,
        sort_by=pagination_query.sort_by,
        sort_order=pagination_query.sort_order,
    )
    etag = compute_etag(page.model_dump_json())
    response.headers["ETag"] = etag
    if if_none_match_matches(request.headers.get("if-none-match"), etag):
        return Response(
            status_code=status.HTTP_304_NOT_MODIFIED, headers={"ETag": etag}
        )
    return page


@router.put(
    "/users/{user_id}",
    dependencies=[Security(get_current_user, scopes=["users:write"])],
    responses={
        401: _UNAUTHORIZED_RESPONSE,
        403: _FORBIDDEN_RESPONSE,
        404: _NOT_FOUND_RESPONSE,
        409: _CONFLICT_RESPONSE,
        500: _UNHANDLED_ERROR_RESPONSE,
    },
)
async def update_user(
    users_controller: UsersControllerDepends, user_id: UUID, user_request: UserRequest
) -> UserResponse:
    """
    Update a user's username by ID.
    """
    try:
        user = await users_controller.update_user(user_id, user_request.username)
        return UserResponse.from_core_model(user)
    except UserNotFoundError as err:
        raise HTTPException(status_code=404, detail=err.message) from err
    except UsernameAlreadyInUseError as err:
        raise HTTPException(status_code=409, detail=err.message) from err


@router.delete(
    "/users/{user_id}",
    dependencies=[Security(get_current_user, scopes=["users:write"])],
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={
        401: _UNAUTHORIZED_RESPONSE,
        403: _FORBIDDEN_RESPONSE,
        404: _NOT_FOUND_RESPONSE,
        500: _UNHANDLED_ERROR_RESPONSE,
    },
)
async def delete_user(users_controller: UsersControllerDepends, user_id: UUID) -> None:
    """
    Delete a user by ID.
    """
    try:
        await users_controller.delete_user(user_id)
    except UserNotFoundError as err:
        raise HTTPException(status_code=404, detail=err.message) from err
