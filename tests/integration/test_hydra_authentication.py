import base64
import os

import pytest
from httpx2 import AsyncClient

from app.adapters.configuration.settings import settings


@pytest.fixture
async def hydra_access_token() -> str:
    client_id = os.environ.get("HYDRA_CLIENT_ID")
    client_secret = os.environ.get("HYDRA_CLIENT_SECRET")
    if not client_id or not client_secret:
        pytest.skip("Hydra integration credentials are not configured")

    credentials = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    async with AsyncClient() as client:
        response = await client.post(
            f"{settings.auth.issuer}oauth2/token",
            data={
                "grant_type": "client_credentials",
                "scope": "users:read",
            },
            headers={"Authorization": f"Basic {credentials}"},
        )
    response.raise_for_status()
    return response.json()["access_token"]


@pytest.mark.hydra_integration
async def test_hydra_access_token_verifies_and_enforces_scopes(
    test_client: AsyncClient,
    hydra_access_token: str,
) -> None:
    headers = {"Authorization": f"Bearer {hydra_access_token}"}

    response = await test_client.get("/api/v1/users?page=1", headers=headers)
    assert response.status_code == 200

    response = await test_client.post(
        "/api/v1/users",
        headers=headers,
        json={"username": "hydrauser"},
    )
    assert response.status_code == 403
