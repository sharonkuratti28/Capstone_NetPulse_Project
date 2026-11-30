import asyncio
from uuid import UUID

from fastapi import Request
import pytest

from app.main import create_app
from app.models import DeviceResponse, DeviceStatus, DeviceType
from app.repositories.device_repository import InMemoryDeviceRepository
from app.routes.devices import probe_device, router
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)
from app.services.probe import simulate_device_probe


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