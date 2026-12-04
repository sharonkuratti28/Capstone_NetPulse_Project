import re
import time
import traceback
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import UUID, uuid4

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from sqlalchemy import inspect
from sqlalchemy.engine import Engine
import structlog
from structlog.contextvars import bind_contextvars, clear_contextvars

from app.db import models as _db_models
from app.db.database import Base, engine
from app.config import CORS_ORIGINS
from app.logging_config import configure_logging
from app.routes.analytics import router as analytics_router
from app.routes.alerts import router as alerts_router
from app.routes.auth import router as auth_router
from app.routes.devices import router as devices_router
from app.routes.health import router as health_router
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


logger = structlog.get_logger(__name__)


def initialize_database(bind: Engine) -> None:
    Base.metadata.create_all(bind=bind)
    inspector = inspect(bind)
    for table in Base.metadata.tables.values():
        if not inspector.has_table(table.name):
            continue
        for index in table.indexes:
            index.create(bind=bind, checkfirst=True)


def log_device_error(error: DeviceAlreadyExistsError | DeviceNotFoundError) -> None:
    fields = {"error_type": type(error).__name__}
    if error.args and isinstance(error.args[0], UUID):
        fields["device_id"] = str(error.args[0])
    logger.warning("device_error", **fields)


async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    clear_contextvars()
    started = time.perf_counter()
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    try:
        client_id = request.headers.get("X-Request-ID", "")
        request_id = (
            client_id
            if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", client_id)
            else uuid4().hex
        )
        request.state.request_id = request_id
        bind_contextvars(request_id=request_id)
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    except Exception as error:
        stack_trace = [
            {"file": frame.filename, "line": frame.lineno, "function": frame.name}
            for frame in traceback.extract_tb(error.__traceback__)
        ]
        logger.exception(
            "request_failed",
            error_type=type(error).__name__,
            stack_trace=stack_trace,
            exc_info=False,
        )
        raise
    finally:
        try:
            route = request.scope.get("route")
            logger.info(
                "request_completed",
                method=request.method,
                path=getattr(route, "path", None) or request.url.path,
                status_code=status_code,
                duration_ms=(time.perf_counter() - started) * 1000,
            )
        finally:
            clear_contextvars()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    initialize_database(engine)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="NetPulse API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.middleware("http")(request_id_middleware)

    @app.middleware("http")
    async def security_headers_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, error: Exception) -> Response:
        request_id = getattr(request.state, "request_id", None)
        headers = {"X-Request-ID": request_id} if request_id is not None else None
        return PlainTextResponse("Internal Server Error", status_code=500, headers=headers)

    @app.exception_handler(DeviceAlreadyExistsError)
    async def device_already_exists_handler(
        request: Request, error: DeviceAlreadyExistsError
    ) -> JSONResponse:
        log_device_error(error)
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": "Device already exists"},
        )

    @app.exception_handler(DeviceNotFoundError)
    async def device_not_found_handler(
        request: Request, error: DeviceNotFoundError
    ) -> JSONResponse:
        log_device_error(error)
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": "Device not found"},
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(CORS_ORIGINS),
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        max_age=600,
    )

    app.include_router(auth_router)
    app.include_router(devices_router)
    app.include_router(alerts_router)
    app.include_router(analytics_router)
    app.include_router(health_router)
    return app


app = create_app()