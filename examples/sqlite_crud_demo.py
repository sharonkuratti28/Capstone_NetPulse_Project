from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.database import Base
from app.db.models import DeviceRow


def main() -> None:
    with TemporaryDirectory(prefix="netpulse-crud-") as temporary_directory:
        database_path = Path(temporary_directory) / "crud-demo.db"
        engine = create_engine(
            f"sqlite:///{database_path}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(bind=engine)

        try:
            with Session(engine) as session:
                device_id = uuid4()
                device = DeviceRow(
                    device_id=device_id,
                    name="demo-router",
                    device_type="router",
                    ip_address="192.0.2.40",
                    status="online",
                )

                session.add(device)
                session.commit()
                print("Create: session.add() inserted demo-router.")

                device = session.scalar(
                    select(DeviceRow).where(DeviceRow.device_id == device_id)
                )
                print(f"Read: found {device.name} with status {device.status}.")

                device.status = "offline"
                session.commit()
                print("Update: changed demo-router status to offline.")

                session.delete(device)
                session.commit()
                deleted_device = session.scalar(
                    select(DeviceRow).where(DeviceRow.device_id == device_id)
                )
                print(f"Delete: session.delete() removed demo-router ({deleted_device is None}).")
        finally:
            engine.dispose()

        print("The temporary SQLite database will be removed automatically.")


if __name__ == "__main__":
    main()