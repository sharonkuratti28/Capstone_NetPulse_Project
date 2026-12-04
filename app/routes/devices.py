from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
import structlog

from app.auth import get_current_user, require_admin
from app.models import (
    DeviceCreate, DeviceResponse, DeviceStatus, DeviceSummary, DeviceType, StatusUpdate,
)
from app.repositories.dependencies import DeviceRepositoryDependency
from app.services.probe import simulate_device_probe
from app.services.device_service import DeviceService

router = APIRouter(prefix="/devices", tags=["devices"])
logger = structlog.get_logger(__name__)


def get_device_service(repository: DeviceRepositoryDependency) -> DeviceService:
    return DeviceService(repository)


ServiceDependency = Annotated[DeviceService, Depends(get_device_service)]


@router.get("", response_model=list[DeviceResponse], dependencies=[Depends(get_current_user)])
def list_devices(
    service: ServiceDependency,
    status: DeviceStatus | None = None,
    device_type: DeviceType | None = None,
    search: str | None = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
    offset: Annotated[int | None, Query(ge=0)] = None,
) -> list[DeviceResponse]:
    return service.list(status, device_type, search, limit, offset)


@router.post(
    "",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "A device with this ID already exists."}},
    dependencies=[Depends(require_admin)],
)
def create_device(data: DeviceCreate, service: ServiceDependency) -> DeviceResponse:
    device = DeviceResponse(**data.model_dump())
    logger.info("device_registration_requested", device_id=str(device.device_id))
    return service.register(device)


@router.get("/summary", response_model=DeviceSummary, dependencies=[Depends(get_current_user)])
def get_device_summary(service: ServiceDependency) -> DeviceSummary:
    return service.get_device_summary()


@router.get(
    "/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found."}},
    dependencies=[Depends(get_current_user)],
)
def get_device(device_id: UUID, service: ServiceDependency) -> DeviceResponse:
    return service.get(device_id)


@router.get("/{device_id}/probe", dependencies=[Depends(get_current_user)])
async def probe_device(
    device_id: UUID, service: ServiceDependency
) -> dict[str, str | bool]:
    service.get_device(device_id)
    return await simulate_device_probe(str(device_id))


@router.patch(
    "/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found."}},
    dependencies=[Depends(require_admin)],
)
def update_device(
    device_id: UUID, data: StatusUpdate, service: ServiceDependency
) -> DeviceResponse:
    return service.update_status(device_id, data.status)