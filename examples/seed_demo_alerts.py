import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from sqlalchemy import create_engine, delete, inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow


DEMO_PREFIX = "[NETPULSE HANDS-ON 7 DEMO]"
DEMO_MESSAGES = (
    f"{DEMO_PREFIX} repeated alert 1: simulated link flap",
    f"{DEMO_PREFIX} repeated alert 2: simulated link flap",
    f"{DEMO_PREFIX} latest alert: simulated interface recovery",
)
DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[1] / "netpulse.db"


def _require_alert_schema(bind: Engine) -> None:
    inspector = inspect(bind)
    if not inspector.has_table("devices"):
        raise RuntimeError("The devices table does not exist; no rows were changed.")
    if not inspector.has_table("alerts"):
        raise RuntimeError("The alerts table does not exist; no rows were changed.")


def seed_demo_alerts(bind: Engine) -> list[int]:
    _require_alert_schema(bind)
    with Session(bind=bind) as session, session.begin():
        existing_messages = set(
            session.scalars(
                select(AlertRow.message).where(AlertRow.message.in_(DEMO_MESSAGES))
            ).all()
        )
        devices = session.scalars(
            select(DeviceRow).order_by(DeviceRow.name, DeviceRow.device_id)
        ).all()
        if not devices:
            raise RuntimeError("No existing devices are available for demo alerts.")

        primary_device = next(
            (device for device in devices if device.device_type == "router"),
            devices[0],
        )
        secondary_device = next(
            (device for device in devices if device.device_id != primary_device.device_id),
            primary_device,
        )
        destinations = (primary_device, primary_device, secondary_device)
        timestamp = datetime.now(timezone.utc)
        for index, (message, device) in enumerate(zip(DEMO_MESSAGES, destinations)):
            if message not in existing_messages:
                session.add(
                    AlertRow(
                        device_id=device.device_id,
                        message=message,
                        timestamp=timestamp + timedelta(microseconds=index),
                    )
                )

        session.flush()
        return session.scalars(
            select(AlertRow.alert_id)
            .where(AlertRow.message.in_(DEMO_MESSAGES))
            .order_by(AlertRow.alert_id)
        ).all()


def cleanup_demo_alerts(bind: Engine) -> int:
    _require_alert_schema(bind)
    with Session(bind=bind) as session, session.begin():
        result = session.execute(
            delete(AlertRow).where(AlertRow.message.startswith(DEMO_PREFIX))
        )
        return result.rowcount or 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed or remove NetPulse demo alerts.")
    parser.add_argument(
        "--database",
        type=Path,
        default=DEFAULT_DATABASE_PATH,
        help="Existing SQLite database path (default: repository netpulse.db).",
    )
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="Delete only alerts marked with the Hands-on 7 demo prefix.",
    )
    args = parser.parse_args()
    database_path = args.database.expanduser().resolve()
    if not database_path.is_file():
        parser.error(f"Database does not exist; refusing to create it: {database_path}")

    bind = create_engine(
        f"sqlite:///{database_path}",
        connect_args={"check_same_thread": False},
    )
    try:
        if args.cleanup:
            removed = cleanup_demo_alerts(bind)
            print(f"Removed {removed} demo alerts from {database_path}.")
        else:
            alert_ids = seed_demo_alerts(bind)
            print(f"Demo alert IDs in {database_path}: {alert_ids}")
    finally:
        bind.dispose()


if __name__ == "__main__":
    main()