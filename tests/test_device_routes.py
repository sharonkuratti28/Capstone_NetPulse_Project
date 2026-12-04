import asyncio
import json
import logging
from types import SimpleNamespace
from uuid import UUID

import anyio
from fastapi import Request
from fastapi.responses import Response
import pytest
import structlog

from app.auth import get_current_user
from app.db.models import UserRow
from app.main import create_app, lifespan, request_id_middleware
from app.logging_config import configure_logging
from app.models import DeviceCreate, DeviceResponse, DeviceStatus, DeviceType
from app.repositories.device_repository import InMemoryDeviceRepository
from app.repositories.dependencies import get_device_repository
from app.routes.devices import create_device, probe_device, router
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)
from app.services.probe import simulate_device_probe


def test_registration_events_share_bound_request_context(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app_logger = logging.getLogger("app")
    original_level = app_logger.level
    try:
        configure_logging()
        structlog.contextvars.bind_contextvars(request_id="request-123")
        device = create_device(
            DeviceCreate(name="private-name", device_type="router", ip_address="192.0.2.1"),
            DeviceService(InMemoryDeviceRepository()),
        )

        payloads = [
            json.loads(record.getMessage()) for record in caplog.records
            if json.loads(record.getMessage())["event"] != "request_completed"
        ]
        assert [payload["event"] for payload in payloads] == [
            "device_registration_requested", "device_registered"
        ]
        for payload in payloads:
            assert set(payload) == {"event", "level", "timestamp", "device_id", "request_id"}
            assert payload["request_id"] == "request-123"
            assert payload["device_id"] == str(device.device_id)
            assert payload["level"] == "info"
    finally:
        structlog.contextvars.unbind_contextvars("request_id")
        app_logger.setLevel(original_level)


def test_workflow_events_inherit_middleware_request_id(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def exercise() -> None:
        app = create_app()
        repository = InMemoryDeviceRepository()
        app.dependency_overrides[get_device_repository] = lambda: repository
        app.dependency_overrides[get_current_user] = lambda: UserRow(
            user_id=1,
            username="test-admin",
            hashed_password="unused-by-auth-tests",
            role="admin",
        )

        async def send_request(method: str, path: str, body: dict, request_id: str) -> dict:
            messages: list[dict] = []
            received = False

            async def receive() -> dict:
                nonlocal received
                if not received:
                    received = True
                    return {
                        "type": "http.request",
                        "body": json.dumps(body).encode(),
                        "more_body": False,
                    }
                await anyio.sleep_forever()

            async def send(message: dict) -> None:
                messages.append(message)

            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": method,
                "scheme": "http",
                "path": path,
                "raw_path": path.encode(),
                "query_string": b"",
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"x-request-id", request_id.encode()),
                ],
                "server": ("test", 80),
                "client": ("test", 1234),
            }
            await app(scope, receive, send)
            start = next(
                message for message in messages if message["type"] == "http.response.start"
            )
            assert start["status"] == (201 if method == "POST" else 200)
            assert dict(start["headers"])[b"x-request-id"] == request_id.encode()
            return json.loads(b"".join(message.get("body", b"") for message in messages))

        created = await send_request(
            "POST",
            "/devices",
            {"name": "private-name", "device_type": "router", "ip_address": "192.0.2.1"},
            "registration-request",
        )
        await send_request(
            "PATCH", f"/devices/{created['device_id']}/status", {"status": "offline"},
            "status-request",
        )

        payloads = [
            json.loads(record.getMessage()) for record in caplog.records
            if json.loads(record.getMessage())["event"] != "request_completed"
        ]
        assert [payload["event"] for payload in payloads] == [
            "device_registration_requested",
            "device_registered",
            "device_status_changed",
            "offline_alert_created",
        ]
        assert [payload["request_id"] for payload in payloads] == [
            "registration-request", "registration-request", "status-request", "status-request"
        ]
        for payload in payloads:
            assert set(payload) == {"event", "level", "timestamp", "device_id", "request_id"}
            assert payload["device_id"] == created["device_id"]
            assert payload["level"] == "info"
        assert len(repository.list_alerts()) == 1

    app_logger = logging.getLogger("app")
    original_level = app_logger.level
    try:
        configure_logging()
        asyncio.run(exercise())
    finally:
        app_logger.setLevel(original_level)


@pytest.mark.parametrize("outcome", ["ok", "missing", "duplicate", "unexpected", "unmatched"])
def test_request_completion_and_error_logging(
    outcome: str, caplog: pytest.LogCaptureFixture
) -> None:
    async def exercise() -> None:
        app = create_app()
        device_id = UUID("00000000-0000-0000-0000-000000000001")
        secret = "private-token-and-credentials"

        @app.get("/test/{device_id}")
        async def route(device_id: UUID) -> dict:
            if outcome == "missing":
                raise DeviceNotFoundError(device_id)
            if outcome == "duplicate":
                raise DeviceAlreadyExistsError(device_id)
            if outcome == "unexpected":
                raise RuntimeError(secret)
            return {"status": "ok"}

        path = "/unmatched" if outcome == "unmatched" else f"/test/{device_id}"
        messages: list[dict] = []
        received = False

        async def receive() -> dict:
            nonlocal received
            if not received:
                received = True
                return {"type": "http.request", "body": b"", "more_body": False}
            await anyio.sleep_forever()

        async def send(message: dict) -> None:
            messages.append(message)

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": f"token={secret}".encode(),
            "headers": [(b"x-request-id", b"test-request")],
            "server": ("test", 80),
            "client": ("test", 1234),
        }
        if outcome == "unexpected":
            with pytest.raises(RuntimeError, match=secret):
                await app(scope, receive, send)
        else:
            await app(scope, receive, send)

        expected_status = {
            "ok": 200, "missing": 404, "duplicate": 409,
            "unexpected": 500, "unmatched": 404,
        }[outcome]
        start = next(message for message in messages if message["type"] == "http.response.start")
        assert start["status"] == expected_status
        if outcome in {"missing", "duplicate"}:
            body = b"".join(message.get("body", b"") for message in messages)
            expected_detail = "Device not found" if outcome == "missing" else "Device already exists"
            assert json.loads(body) == {"detail": expected_detail}

        payloads = [json.loads(record.getMessage()) for record in caplog.records]
        completed = [payload for payload in payloads if payload["event"] == "request_completed"]
        assert len(completed) == 1
        assert completed[0]["request_id"] == "test-request"
        assert completed[0]["method"] == "GET"
        assert completed[0]["path"] == ("/unmatched" if outcome == "unmatched" else "/test/{device_id}")
        assert completed[0]["status_code"] == expected_status
        assert completed[0]["duration_ms"] >= 0
        assert all(secret not in record.getMessage() for record in caplog.records)

        warnings = [payload for payload in payloads if payload["level"] == "warning"]
        errors = [payload for payload in payloads if payload["level"] == "error"]
        if outcome in {"missing", "duplicate"}:
            assert len(warnings) == 1
            assert warnings[0]["event"] == "device_error"
            assert warnings[0]["device_id"] == str(device_id)
            assert warnings[0]["error_type"] == (
                "DeviceNotFoundError" if outcome == "missing" else "DeviceAlreadyExistsError"
            )
            assert warnings[0]["request_id"] == "test-request"
        else:
            assert warnings == []
        if outcome == "unexpected":
            assert len(errors) == 1
            assert errors[0]["event"] == "request_failed"
            assert errors[0]["error_type"] == "RuntimeError"
            assert errors[0]["request_id"] == "test-request"
            assert errors[0]["stack_trace"]
            assert any(frame["function"] == "route" for frame in errors[0]["stack_trace"])
        else:
            assert errors == []

    app_logger = logging.getLogger("app")
    original_level = app_logger.level
    try:
        configure_logging()
        asyncio.run(exercise())
    finally:
        app_logger.setLevel(original_level)


def test_request_duration_uses_performance_counter(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async def exercise() -> None:
        request = Request({
            "type": "http", "method": "GET", "path": "/health", "headers": [],
            "query_string": b"token=private",
        })

        async def call_next(request: Request) -> Response:
            return Response(status_code=204)

        response = await request_id_middleware(request, call_next)
        payload = json.loads(caplog.records[-1].getMessage())
        assert payload["event"] == "request_completed"
        assert payload["request_id"] == response.headers["X-Request-ID"]
        assert payload["path"] == "/health"
        assert payload["status_code"] == 204
        assert payload["duration_ms"] == pytest.approx(125.0)
        assert "private" not in caplog.records[-1].getMessage()

    readings = iter([100.0, 100.125])
    monkeypatch.setattr("app.main.time", SimpleNamespace(perf_counter=lambda: next(readings)))
    app_logger = logging.getLogger("app")
    original_level = app_logger.level
    try:
        configure_logging()
        asyncio.run(exercise())
    finally:
        app_logger.setLevel(original_level)


@pytest.mark.parametrize("error_type", [DeviceNotFoundError, DeviceAlreadyExistsError])
def test_domain_warning_ignores_untrusted_exception_arguments(
    error_type: type[Exception], caplog: pytest.LogCaptureFixture
) -> None:
    app_logger = logging.getLogger("app")
    original_level = app_logger.level
    try:
        configure_logging()
        app = create_app()
        handler = app.exception_handlers[error_type]
        request = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
        asyncio.run(handler(request, error_type("private-token")))
        assert len(caplog.records) == 1
        payload = json.loads(caplog.records[0].getMessage())
        assert payload["error_type"] == error_type.__name__
        assert "device_id" not in payload
        assert "private-token" not in caplog.records[0].getMessage()
    finally:
        app_logger.setLevel(original_level)


@pytest.mark.parametrize(
    ("client_id", "accepted"),
    [
        ("valid_ID-123", True),
        ("a", True),
        ("a" * 64, True),
        (None, False),
        ("", False),
        ("a" * 65, False),
        ("bad value", False),
        ("bad.value", False),
        ("caf\u00e9", False),
    ],
)
def test_request_id_validation_and_context_cleanup(
    client_id: str | None, accepted: bool
) -> None:
    async def exercise() -> None:
        structlog.contextvars.bind_contextvars(stale="private")
        headers = [] if client_id is None else [(b"x-request-id", client_id.encode("latin-1"))]
        request = Request(
            {"type": "http", "method": "GET", "path": "/", "headers": headers}
        )
        observed_ids: list[str] = []

        async def call_next(request: Request) -> Response:
            context = structlog.contextvars.get_contextvars()
            assert set(context) == {"request_id"}
            observed_ids.append(context["request_id"])
            return Response()

        response = await request_id_middleware(request, call_next)
        request_id = response.headers["X-Request-ID"]
        assert observed_ids == [request_id]
        if accepted:
            assert request_id == client_id
        else:
            assert len(request_id) == 32
            assert UUID(hex=request_id).version == 4
        assert structlog.contextvars.get_contextvars() == {}

    asyncio.run(exercise())


def test_concurrent_requests_have_isolated_context() -> None:
    async def exercise() -> None:
        ready = asyncio.Event()
        observed: list[str] = []

        async def run_request(request_id: str) -> None:
            request = Request(
                {"type": "http", "method": "GET", "path": "/", "headers": [(b"x-request-id", request_id.encode())]}
            )

            async def call_next(request: Request) -> Response:
                observed.append(structlog.contextvars.get_contextvars()["request_id"])
                if len(observed) == 2:
                    ready.set()
                await ready.wait()
                assert structlog.contextvars.get_contextvars()["request_id"] == request_id
                return Response()

            response = await request_id_middleware(request, call_next)
            assert response.headers["X-Request-ID"] == request_id
            assert structlog.contextvars.get_contextvars() == {}

        await asyncio.gather(run_request("first"), run_request("second"))
        assert set(observed) == {"first", "second"}

    asyncio.run(exercise())


def test_request_id_context_is_cleared_on_exception() -> None:
    async def exercise() -> None:
        request = Request({"type": "http", "method": "GET", "path": "/", "headers": []})

        async def call_next(request: Request) -> Response:
            assert "request_id" in structlog.contextvars.get_contextvars()
            raise RuntimeError("request failed")

        with pytest.raises(RuntimeError, match="request failed"):
            await request_id_middleware(request, call_next)
        assert structlog.contextvars.get_contextvars() == {}

    asyncio.run(exercise())


@pytest.mark.parametrize("client_id", ["request-123", "private invalid header"])
def test_request_id_reaches_device_logs_and_error_response(
    caplog: pytest.LogCaptureFixture, client_id: str
) -> None:
    async def exercise() -> None:
        app = create_app()
        repository = InMemoryDeviceRepository()
        app.dependency_overrides[get_device_repository] = lambda: repository
        app.dependency_overrides[get_current_user] = lambda: UserRow(
            user_id=1,
            username="test-admin",
            hashed_password="unused-by-auth-tests",
            role="admin",
        )
        device_id = "00000000-0000-0000-0000-000000000001"
        messages: list[dict] = []
        received = False

        async def receive() -> dict:
            nonlocal received
            if not received:
                received = True
                return {"type": "http.request", "body": b"", "more_body": False}
            await anyio.sleep_forever()

        async def send(message: dict) -> None:
            messages.append(message)

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": f"/devices/{device_id}",
            "raw_path": f"/devices/{device_id}".encode(),
            "query_string": b"",
            "headers": [(b"x-request-id", client_id.encode())],
            "server": ("test", 80),
            "client": ("test", 1234),
        }
        await app(scope, receive, send)
        start = next(
            message for message in messages if message["type"] == "http.response.start"
        )
        assert start["status"] == 404
        request_id = dict(start["headers"])[b"x-request-id"].decode()
        if client_id == "request-123":
            assert request_id == client_id
        else:
            assert len(request_id) == 32
            assert UUID(hex=request_id).version == 4
        body = b"".join(message.get("body", b"") for message in messages)
        assert json.loads(body) == {"detail": "Device not found"}
        payload = next(
            json.loads(record.getMessage()) for record in caplog.records
            if json.loads(record.getMessage())["event"] == "device_error"
        )
        assert payload["request_id"] == request_id
        assert payload["event"] == "device_error"
        assert payload["error_type"] == "DeviceNotFoundError"
        assert payload["device_id"] == device_id
        if request_id != client_id:
            assert all(client_id not in record.getMessage() for record in caplog.records)

    app_logger = logging.getLogger("app")
    original_level = app_logger.level
    try:
        configure_logging()
        asyncio.run(exercise())
    finally:
        app_logger.setLevel(original_level)


def test_logging_configuration_preserves_existing_handlers() -> None:
    root_logger = logging.getLogger()
    app_logger = logging.getLogger("app")
    uvicorn_logger = logging.getLogger("uvicorn")
    root_handlers = root_logger.handlers[:]
    uvicorn_handlers = uvicorn_logger.handlers[:]
    original_level = app_logger.level
    try:
        configure_logging()
        configure_logging()
        assert app_logger.level == logging.INFO
        assert root_logger.handlers == root_handlers
        assert uvicorn_logger.handlers == uvicorn_handlers
    finally:
        app_logger.setLevel(original_level)


def test_logging_configuration_adds_only_one_fallback_handler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root_logger = logging.getLogger()
    app_logger = logging.getLogger("app")
    original_level = app_logger.level
    monkeypatch.setattr(root_logger, "handlers", [])
    try:
        configure_logging()
        configure_logging()
        assert len(root_logger.handlers) == 1
    finally:
        for handler in root_logger.handlers:
            handler.close()
        app_logger.setLevel(original_level)


def test_logging_outputs_one_json_line_with_context(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root_logger = logging.getLogger()
    app_logger = logging.getLogger("app")
    original_level = app_logger.level
    monkeypatch.setattr(root_logger, "handlers", [])
    device_id = "00000000-0000-0000-0000-000000000001"
    try:
        configure_logging()
        configure_logging()
        structlog.contextvars.bind_contextvars(device_id=device_id)
        structlog.get_logger("app.test").info("device_registered")

        lines = capsys.readouterr().err.splitlines()
        assert len(lines) == 1
        payload = json.loads(lines[0])
        assert set(payload) == {"event", "level", "timestamp", "device_id"}
        assert payload["event"] == "device_registered"
        assert payload["level"] == "info"
        assert payload["device_id"] == device_id
    finally:
        structlog.contextvars.unbind_contextvars("device_id")
        for handler in root_logger.handlers:
            handler.close()
        app_logger.setLevel(original_level)


@pytest.mark.parametrize(
    "field", ["password", "token", "TOKEN", "Api_Key", "Authorization", "SECRET"]
)
def test_logging_redacts_sensitive_fields(
    field: str, caplog: pytest.LogCaptureFixture
) -> None:
    app_logger = logging.getLogger("app")
    original_level = app_logger.level
    try:
        configure_logging()
        structlog.get_logger("app.test").info(
            "redaction_test",
            device_id="RTR-TEST",
            access_token="safe-value",
            **{field: "DEMO-DO-NOT-USE"},
        )

        assert len(caplog.records) == 1
        payload = json.loads(caplog.records[0].getMessage())
        assert payload[field] == "***"
        assert payload["device_id"] == "RTR-TEST"
        assert payload["access_token"] == "safe-value"
        assert "DEMO-DO-NOT-USE" not in caplog.records[0].getMessage()
    finally:
        app_logger.setLevel(original_level)


def test_logging_redacts_sensitive_context(caplog: pytest.LogCaptureFixture) -> None:
    app_logger = logging.getLogger("app")
    original_level = app_logger.level
    try:
        configure_logging()
        structlog.contextvars.bind_contextvars(token="DEMO-DO-NOT-USE")
        structlog.get_logger("app.test").info("redaction_test", device_id="RTR TEST")

        assert len(caplog.records) == 1
        payload = json.loads(caplog.records[0].getMessage())
        assert payload["token"] == "***"
        assert payload["device_id"] == "RTR TEST"
        assert "DEMO-DO-NOT-USE" not in caplog.records[0].getMessage()
    finally:
        structlog.contextvars.unbind_contextvars("token")
        app_logger.setLevel(original_level)


def test_startup_configures_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr("app.main.configure_logging", lambda: calls.append("logging"))
    monkeypatch.setattr(
        "app.main.Base.metadata.create_all", lambda **kwargs: calls.append("database")
    )

    async def start_app() -> None:
        async with lifespan(create_app()):
            pass

    asyncio.run(start_app())
    assert calls == ["logging", "database"]


def test_device_summary_route_precedes_device_id_route() -> None:
    route_paths = [route.path for route in router.routes]

    assert route_paths.index("/devices/summary") < route_paths.index(
        "/devices/{device_id}"
    )


def test_domain_exception_handlers_preserve_error_responses() -> None:
    app = create_app()
    request = Request(
        {"type": "http", "method": "GET", "path": "/", "headers": []}
    )
    duplicate_handler = app.exception_handlers[DeviceAlreadyExistsError]
    missing_handler = app.exception_handlers[DeviceNotFoundError]

    duplicate_response = asyncio.run(
        duplicate_handler(request, DeviceAlreadyExistsError())
    )
    missing_response = asyncio.run(missing_handler(request, DeviceNotFoundError()))

    assert duplicate_response.status_code == 409
    assert duplicate_response.body == b'{"detail":"Device already exists"}'
    assert missing_response.status_code == 404
    assert missing_response.body == b'{"detail":"Device not found"}'


def test_simulate_device_probe_returns_deterministic_result() -> None:
    result = asyncio.run(simulate_device_probe("device-123"))

    assert result == {
        "device_id": "device-123",
        "reachable": True,
        "simulated": True,
    }


def test_probe_requires_existing_device_and_does_not_mutate_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = InMemoryDeviceRepository()
    service = DeviceService(repository)
    device = DeviceResponse(
        name="core-router",
        device_type=DeviceType.ROUTER,
        ip_address="192.0.2.1",
        status=DeviceStatus.ONLINE,
    )
    repository.add_device(device)
    probe_calls: list[str] = []

    async def fake_probe(device_id: str) -> dict[str, str | bool]:
        probe_calls.append(device_id)
        return {"device_id": device_id, "reachable": True, "simulated": True}

    monkeypatch.setattr("app.routes.devices.simulate_device_probe", fake_probe)

    response = asyncio.run(probe_device(device.device_id, service))

    assert response["device_id"] == str(device.device_id)
    assert probe_calls == [str(device.device_id)]
    assert repository.get_device(device.device_id).status == DeviceStatus.ONLINE
    assert repository.list_alerts() == []

    with pytest.raises(DeviceNotFoundError):
        asyncio.run(
            probe_device(UUID("00000000-0000-0000-0000-000000000001"), service)
        )

    assert probe_calls == [str(device.device_id)]