from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.dependencies.database import DatabaseStateDepends

from app.api import API_VERSION, Tags
from app.api.models.health import (
    Check,
    CheckType,
    HealthCheckResponse,
    HealthJSONResponse,
    HealthStatus,
)
from app.core.constants import constants

router = APIRouter(tags=[Tags.Health])


@router.get(
    "/health",
    response_class=HealthJSONResponse,
    response_model_exclude_none=True,
)
async def health_check(
    response: Response,
    database_state: DatabaseStateDepends,
    check_type: Annotated[CheckType, Query()] = CheckType.LIVENESS,
) -> HealthCheckResponse:
    """
    Health check endpoint to verify that the API is running.
    """
    if check_type == CheckType.LIVENESS:
        return HealthCheckResponse(
            status=HealthStatus.PASS,
            version=API_VERSION,
            release_id=constants.version,
            notes=None,
            checks=None,
        )
    datastore_health_status = (
        HealthStatus.PASS if database_state["healthy"] else HealthStatus.FAIL
    )
    if datastore_health_status == HealthStatus.PASS:
        response.status_code = status.HTTP_200_OK
        notes = [
            f"datastoreSchemaVersion={database_state['schema_revision']}",
        ]
    else:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        notes = None
    return HealthCheckResponse(
        status=datastore_health_status,
        version=API_VERSION,
        release_id=constants.version,
        notes=notes,
        checks={
            "datastore:health": Check(
                component_type="datastore",
                status=datastore_health_status,
            )
        },
    )
