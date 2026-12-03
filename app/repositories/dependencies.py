from typing import Annotated

from fastapi import Depends

from app.db.database import SessionDependency
from app.repositories.contracts import AnalyticsRepository, DeviceRepository
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository


def get_device_repository(session: SessionDependency) -> DeviceRepository:
    return SQLAlchemyDeviceRepository(session)


def get_analytics_repository(session: SessionDependency) -> AnalyticsRepository:
    return SQLAlchemyDeviceRepository(session)


DeviceRepositoryDependency = Annotated[
    DeviceRepository, Depends(get_device_repository)
]
AnalyticsRepositoryDependency = Annotated[
    AnalyticsRepository, Depends(get_analytics_repository)
]