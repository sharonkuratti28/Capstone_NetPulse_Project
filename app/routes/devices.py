from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.models import DeviceCreate, DeviceResponse, StatusUpdate
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)

router = APIRouter(prefix="/devices", tags=["devices"])


def get_device_service(request: Request) -> DeviceService:
    return request.app.state.device_service


ServiceDependency = Annotated[DeviceService, Depends(get_device_service)]


@router.get("", response_model=list[DeviceResponse])
def list_devices(service: ServiceDependency) -> list[DeviceResponse]:
    return service.list()


@router.post(
    "",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "A device with this ID already exists."}},
)
def create_device(data: DeviceCreate, service: ServiceDependency) -> DeviceResponse:
    try:
        return service.register(DeviceResponse(**data.model_dump()))
    except DeviceAlreadyExistsError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Device already exists"
        ) from error


@router.get(
    "/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found."}},
)
def get_device(device_id: UUID, service: ServiceDependency) -> DeviceResponse:
    try:
        return service.get(device_id)
    except DeviceNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Device not found"
        ) from error


@router.patch(
    "/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found."}},
)
def update_device(
    device_id: UUID, data: StatusUpdate, service: ServiceDependency
) -> DeviceResponse:
    try:
        return service.update_status(device_id, data.status)
    except DeviceNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Device not found"
        ) from error