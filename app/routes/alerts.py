from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.models import AlertResponse
from app.repositories.device_repository import InMemoryDeviceRepository

router = APIRouter(prefix="/alerts", tags=["alerts"])


def get_device_repository(request: Request) -> InMemoryDeviceRepository:
    return request.app.state.device_repository


RepositoryDependency = Annotated[
    InMemoryDeviceRepository, Depends(get_device_repository)
]


@router.get("", response_model=list[AlertResponse])
def list_alerts(repository: RepositoryDependency) -> list[AlertResponse]:
    return repository.list_alerts()