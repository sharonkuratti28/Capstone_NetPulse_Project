from typing import Annotated

from fastapi import Depends

from app.db.database import SessionDependency
from app.repositories.contracts import DeviceRepository
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository


def get_device_repository(session: SessionDependency) -> DeviceRepository:
    return SQLAlchemyDeviceRepository(session)


DeviceRepositoryDependency = Annotated[
    DeviceRepository, Depends(get_device_repository)
]