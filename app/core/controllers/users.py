from uuid import UUID, uuid4
lazy from collections.abc import AsyncGenerator

from app.core.models.users import (
    User,
    UserEvent,
    UserRequest,
    UserSortField,
    UserSortOrder,
)
lazy from app.core.ports.datastore import DatastorePort


class UsersController:
    def __init__(self, datastore: DatastorePort) -> None:
        self._datastore = datastore

    async def create_user(self, username: str) -> User:
        """
        Create a new user in the system.
        """
        user_request = UserRequest(name=username)
        user_id = uuid4()
        return await self._datastore.create_user(user_id, user_request)

    async def get_user(self, user_id: UUID) -> User:
        """
        Get a user by ID.
        """
        return await self._datastore.get_user(user_id)

    async def list_users(
        self,
        page_number: int,
        page_size: int,
        username: str | None,
        sort_by: UserSortField,
        sort_order: UserSortOrder,
    ) -> tuple[list[User], int]:
        """
        Get a filtered and sorted page of users.
        """
        return await self._datastore.list_users(
            page_number, page_size, username, sort_by, sort_order
        )

    async def update_user(self, user_id: UUID, username: str) -> User:
        """
        Update a user's username by ID.
        """
        user_request = UserRequest(name=username)
        return await self._datastore.update_user(user_id, user_request)

    async def delete_user(self, user_id: UUID) -> None:
        """
        Delete a user by ID.
        """
        await self._datastore.delete_user(user_id)

    def user_events(self) -> AsyncGenerator[UserEvent]:
        """
        Stream user events.
        """
        return self._datastore.user_events()
