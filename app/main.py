from types import MethodType
from typing import Any
lazy from collections.abc import AsyncGenerator

from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.telemetry import TelemetryConfig

from app.adapters.logging.audit import configure_audit_logging
from app.api.dependencies.database import (
    database_state_lifespan,
    session_factory_lifespan,
)
from app.api.handlers import (
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.api.middlewares.correlation_id import CorrelationIdMiddleware
from app.api.middlewares.http_audit import HttpAuditLogMiddleware
from app.api.routes.router import router
from app.core.constants import constants

configure_audit_logging()


def configure_openapi(app: FastAPI) -> None:
    def custom_openapi(self: FastAPI) -> dict[str, Any]:
        if self.openapi_schema:
            return self.openapi_schema

        schema = get_openapi(
            title=self.title,
            version=self.version,
            description=self.description,
            routes=self.routes,
        )
        for path_item in schema.get("paths", {}).values():
            for operation in path_item.values():
                if isinstance(operation, dict):
                    operation.get("responses", {}).pop("422", None)
        self.openapi_schema = schema
        return schema

    app.__dict__["openapi"] = MethodType(custom_openapi, app)


def _get_application() -> FastAPI:
    """Application Factory"""
    app = FastAPI(
        title=constants.name,
        telemetry=TelemetryConfig(
            auto_configure=True,
            tracing=True,
            metrics=False,
            logs=True,
        ),
        dependencies=[
            Depends(session_factory_lifespan, scope="lifespan"),
            Depends(database_state_lifespan, scope="lifespan"),
        ],
    )
    app.include_router(router=router)
    app.add_middleware(HttpAuditLogMiddleware)
    app.add_middleware(CorrelationIdMiddleware)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # ty: ignore[invalid-argument-type]
    app.add_exception_handler(HTTPException, http_exception_handler)  # ty: ignore[invalid-argument-type]
    app.add_exception_handler(Exception, unhandled_exception_handler)
    configure_openapi(app)
    return app


app = _get_application()
