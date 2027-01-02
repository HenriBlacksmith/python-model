from abc import ABC, abstractmethod
lazy from collections.abc import AsyncGenerator
lazy from uuid import UUID

from app.core.models.users import (
    User,
    UserEvent,
    UserRequest,
    UserSortField,
    UserSortOrder,
)


class DatastorePort(ABC):
    @abstractmethod
    async def create_user(self, user_id: UUID, user_request: UserRequest) -> User: ...

    @abstractmethod
    async def get_user(self, user_id: UUID) -> User: ...

    @abstractmethod
    async def list_users(
        self,
        page_number: int,
        page_size: int,
        username: str | None,
        sort_by: UserSortField,
        sort_order: UserSortOrder,
    ) -> tuple[list[User], int]: ...

    @abstractmethod
    async def update_user(self, user_id: UUID, user_request: UserRequest) -> User: ...

    @abstractmethod
    async def delete_user(self, user_id: UUID) -> None: ...

    @abstractmethod
    def user_events(self) -> AsyncGenerator[UserEvent]: ...
