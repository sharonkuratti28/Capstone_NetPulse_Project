from datetime import timezone
from ipaddress import IPv4Address
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.models import (
    AlertResponse,
    AnalyticsGroupCount,
    DeviceAlertCount,
    DeviceAnalytics,
    DeviceResponse,
    DeviceStatus,
    DeviceType,
    LatestDeviceAlert,
)


class SQLAlchemyDeviceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_device(self, device: DeviceResponse) -> DeviceResponse:
        self._session.add(
            DeviceRow(
                device_id=device.device_id,
                name=device.name,
                device_type=device.device_type.value,
                ip_address=str(device.ip_address),
                status=device.status.value,
            )
        )
        self._session.flush()
        return device.model_copy(deep=True)

    def list_devices(self) -> list[DeviceResponse]:
        rows = self._session.scalars(select(DeviceRow)).all()
        return [self._to_device_response(row) for row in rows]

    def get_device(self, device_id: UUID) -> DeviceResponse | None:
        row = self._session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        return self._to_device_response(row) if row is not None else None

    def update_status(
        self, device_id: UUID, status: DeviceStatus
    ) -> DeviceResponse | None:
        row = self._session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        if row is None:
            return None
        row.status = status.value
        return self._to_device_response(row)

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        self._session.add(
            AlertRow(
                device_id=alert.device_id,
                message=alert.message,
                timestamp=alert.timestamp,
            )
        )
        self._session.flush()
        return alert.model_copy(deep=True)

    def list_alerts(self) -> list[AlertResponse]:
        rows = self._session.scalars(
            select(AlertRow).order_by(AlertRow.alert_id)
        ).all()
        return [self._to_alert_response(row) for row in rows]

    def get_device_analytics(self) -> DeviceAnalytics:
        supported_devices = and_(
            DeviceRow.device_type.in_([device_type.value for device_type in DeviceType]),
            or_(
                DeviceRow.status == DeviceStatus.ONLINE.value,
                DeviceRow.status == DeviceStatus.OFFLINE.value,
            ),
        )
        total_devices = self._session.scalar(
            select(func.count(DeviceRow.device_id))
        ) or 0
        grouped_status = self._session.execute(
            select(DeviceRow.status, func.count(DeviceRow.device_id))
            .where(supported_devices)
            .group_by(DeviceRow.status)
            .order_by(DeviceRow.status)
        ).all()
        grouped_type = self._session.execute(
            select(DeviceRow.device_type, func.count(DeviceRow.device_id))
            .where(supported_devices)
            .group_by(DeviceRow.device_type)
            .order_by(DeviceRow.device_type)
        ).all()
        counts_by_status = {
            value: count for value, count in grouped_status
        }

        alert_counts_statement = (
            select(
                DeviceRow.device_id,
                DeviceRow.name,
                func.count(AlertRow.alert_id).label("alert_count"),
            )
            .outerjoin(AlertRow, AlertRow.device_id == DeviceRow.device_id)
            .group_by(DeviceRow.device_id, DeviceRow.name)
            .order_by(DeviceRow.device_id)
        )
        alert_counts = [
            DeviceAlertCount(
                device_id=device_id,
                device_name=device_name,
                alert_count=alert_count,
            )
            for device_id, device_name, alert_count
            in self._session.execute(alert_counts_statement).all()
        ]

        alert_count = func.count(AlertRow.alert_id)
        repeated_alerts_statement = (
            select(
                DeviceRow.device_id,
                DeviceRow.name,
                alert_count.label("alert_count"),
            )
            .join(AlertRow, AlertRow.device_id == DeviceRow.device_id)
            .group_by(DeviceRow.device_id, DeviceRow.name)
            .having(alert_count > 1)
            .order_by(alert_count.desc(), DeviceRow.device_id)
        )
        repeated_alerts = [
            DeviceAlertCount(
                device_id=device_id,
                device_name=device_name,
                alert_count=count,
            )
            for device_id, device_name, count
            in self._session.execute(repeated_alerts_statement).all()
        ]

        latest_alert_id = (
            select(AlertRow.alert_id)
            .where(
                and_(
                    AlertRow.device_id == DeviceRow.device_id,
                    AlertRow.timestamp.is_not(None),
                )
            )
            .order_by(AlertRow.timestamp.desc(), AlertRow.alert_id.desc())
            .limit(1)
            .correlate(DeviceRow)
            .scalar_subquery()
        )
        latest_alert_statement = (
            select(AlertRow, DeviceRow.device_id, DeviceRow.name)
            .join(DeviceRow, DeviceRow.device_id == AlertRow.device_id)
            .where(AlertRow.alert_id == latest_alert_id)
            .order_by(AlertRow.timestamp.desc(), AlertRow.alert_id.desc())
        )
        latest_alerts = []
        for alert, device_id, device_name in self._session.execute(
            latest_alert_statement
        ).all():
            response = self._to_alert_response(alert)
            latest_alerts.append(
                LatestDeviceAlert(
                    alert_id=alert.alert_id,
                    device_id=device_id,
                    device_name=device_name,
                    message=response.message,
                    timestamp=response.timestamp,
                )
            )

        total_alerts = self._session.scalar(
            select(func.count(AlertRow.alert_id))
        ) or 0
        return DeviceAnalytics(
            total_devices=total_devices,
            online_devices=counts_by_status.get(DeviceStatus.ONLINE.value, 0),
            offline_devices=counts_by_status.get(DeviceStatus.OFFLINE.value, 0),
            counts_by_device_type=[
                AnalyticsGroupCount(value=value, count=count)
                for value, count in grouped_type
            ],
            counts_by_status=[
                AnalyticsGroupCount(value=value, count=count)
                for value, count in grouped_status
            ],
            total_alerts=total_alerts,
            alert_counts_per_device=alert_counts,
            repeated_alert_devices=repeated_alerts,
            latest_alerts=latest_alerts,
        )

    @staticmethod
    def _to_device_response(row: DeviceRow) -> DeviceResponse:
        return DeviceResponse(
            device_id=row.device_id,
            name=row.name,
            device_type=DeviceType(row.device_type),
            ip_address=IPv4Address(row.ip_address),
            status=DeviceStatus(row.status),
        )

    @staticmethod
    def _to_alert_response(row: AlertRow) -> AlertResponse:
        timestamp = row.timestamp
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        return AlertResponse(
            device_id=row.device_id,
            message=row.message,
            timestamp=timestamp,
        )