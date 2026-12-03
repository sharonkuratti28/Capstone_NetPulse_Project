import ipaddress
from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DeviceType(StrEnum):
    ROUTER = "router"
    SWITCH = "switch"
    SERVER = "server"


class DeviceStatus(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"


class DeviceCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "core-router",
                    "device_type": "router",
                    "ip_address": "192.0.2.1",
                    "status": "online",
                }
            ]
        }
    )

    name: str = Field(min_length=1, max_length=100)
    device_type: DeviceType
    ip_address: ipaddress.IPv4Address
    status: DeviceStatus = DeviceStatus.ONLINE

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("ip_address", mode="before")
    @classmethod
    def validate_ipv4(cls, value: object) -> ipaddress.IPv4Address:
        try:
            address = ipaddress.ip_address(value)
        except ValueError as error:
            raise ValueError("ip_address must be a valid IPv4 address") from error
        if not isinstance(address, ipaddress.IPv4Address):
            raise ValueError("ip_address must be an IPv4 address")
        return address


class DeviceResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    device_id: UUID = Field(default_factory=uuid4)
    name: str
    device_type: DeviceType
    ip_address: ipaddress.IPv4Address
    status: DeviceStatus = DeviceStatus.ONLINE


class DeviceSummary(BaseModel):
    total_devices: int
    online_count: int
    offline_count: int
    device_types: list[str]


class StatusUpdate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"status": "offline"}]}
    )

    status: DeviceStatus


class AlertResponse(BaseModel):
    device_id: UUID
    message: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))