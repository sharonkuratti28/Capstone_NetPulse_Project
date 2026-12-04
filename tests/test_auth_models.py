from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.database import Base
from app.db.models import AlertRow, DeviceRow, UserRow


def test_create_all_adds_users_without_replacing_existing_records(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    DeviceRow.__table__.create(engine)
    AlertRow.__table__.create(engine)
    device_id = UUID("00000000-0000-0000-0000-000000000001")
    with Session(engine) as session:
        session.add(DeviceRow(
            device_id=device_id,
            name="Existing router",
            device_type="router",
            ip_address="192.0.2.1",
            status="online",
        ))
        session.add(AlertRow(
            device_id=device_id,
            message="Existing alert",
            timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
        ))
        session.commit()

    Base.metadata.create_all(engine)

    assert inspect(engine).has_table("users")
    with Session(engine) as session:
        assert session.scalar(select(DeviceRow.name)) == "Existing router"
        assert session.scalar(select(AlertRow.message)) == "Existing alert"
    engine.dispose()


def test_user_username_is_unique_and_indexed(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'users.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            UserRow(username="admin", hashed_password="hash-one", role="admin"),
            UserRow(username="viewer", hashed_password="hash-two", role="viewer"),
        ])
        session.commit()
        session.add(UserRow(username="admin", hashed_password="hash-three", role="viewer"))
        with pytest.raises(IntegrityError):
            session.commit()

    username_indexes = [
        index for index in inspect(engine).get_indexes("users")
        if index["column_names"] == ["username"]
    ]
    assert username_indexes and any(index["unique"] for index in username_indexes)
    engine.dispose()


def test_user_role_is_database_constrained(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'users.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(UserRow(username="unknown", hashed_password="hash", role="operator"))
        with pytest.raises(IntegrityError):
            session.commit()
    engine.dispose()