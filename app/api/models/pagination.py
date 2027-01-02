from typing import Annotated, Self
from urllib.parse import urlencode

from annotated_types import Ge, Gt, Le
from pydantic import BaseModel
from pydantic.types import StringConstraints
lazy from pydantic import HttpUrl

from app.adapters.configuration.settings import settings
from app.api.models import APIModel
from app.core.models.users import UserSortField, UserSortOrder


class PaginationQueryParameters(BaseModel):
    page_size: Annotated[int, Gt(gt=0), Le(le=50)] = settings.api.default_page_size
    page: Annotated[int, Gt(gt=0)]
    username: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=1)
    ] = None
    sort_by: UserSortField = "username"
    sort_order: UserSortOrder = "asc"


class PaginationLinks(APIModel):
    self: HttpUrl
    first: HttpUrl
    last: HttpUrl
    prev: HttpUrl | None
    next: HttpUrl | None

    @classmethod
    def build(
        cls,
        path: str,
        page_size: int,
        page: int,
        total: int,
        username: str | None = None,
        sort_by: UserSortField = "username",
        sort_order: UserSortOrder = "asc",
    ) -> PaginationLinks:
        last_page = max(1, (total + page_size - 1) // page_size)

        def page_url(page_number: int) -> HttpUrl:
            query_parameters: dict[str, int | str] = {
                "page": page_number,
                "page_size": page_size,
            }
            if username is not None:
                query_parameters["username"] = username
            if sort_by != "username":
                query_parameters["sort_by"] = sort_by
            if sort_order != "asc":
                query_parameters["sort_order"] = sort_order
            return HttpUrl(
                f"{settings.api.base_url}{path}?{urlencode(query_parameters)}"
            )

        return cls(
            self=page_url(page),
            first=page_url(1),
            last=page_url(last_page),
            prev=None if page == 1 else page_url(min(page - 1, last_page)),
            next=None if page >= last_page else page_url(page + 1),
        )


class PaginatedResponse[T: APIModel](APIModel):
    page_size: Annotated[int, Gt(gt=0)]
    page: Annotated[int, Gt(gt=0)]
    total: Annotated[int, Ge(ge=0)]
    data: list[T]
    links: PaginationLinks

    @classmethod
    def build(
        cls,
        data: list[T],
        path: str,
        page_size: int,
        page: int,
        total: int,
        username: str | None = None,
        sort_by: UserSortField = "username",
        sort_order: UserSortOrder = "asc",
    ) -> Self:
        return cls(
            page_size=page_size,
            page=page,
            total=total,
            data=data,
            links=PaginationLinks.build(
                path, page_size, page, total, username, sort_by, sort_order
            ),
        )
