from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.database import Base
from app.db.models import UserRow
from scripts.seed_users import seed_users


ADMIN_PASSWORD = "test-admin-password"
VIEWER_PASSWORD = "test-viewer-password"


@pytest.fixture
def user_session(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'seed-users.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_seed_users_is_idempotent_and_preserves_existing_accounts(user_session: Session) -> None:
    first = seed_users(user_session, ADMIN_PASSWORD, VIEWER_PASSWORD)
    user_session.commit()
    admin = user_session.scalar(select(UserRow).where(UserRow.username == "netpulse-admin"))
    assert admin is not None
    original_hash = admin.hashed_password

    second = seed_users(user_session, "a-different-admin-password", "a-different-viewer-password")
    user_session.commit()

    assert first == (2, 0, 2)
    assert second == (0, 2, 2)
    assert admin.hashed_password == original_hash
    users = user_session.scalars(select(UserRow).order_by(UserRow.username)).all()
    assert [(user.username, user.role, user.is_active) for user in users] == [
        ("netpulse-admin", "admin", True),
        ("netpulse-viewer", "viewer", True),
    ]


def test_seed_users_preserves_other_learner_accounts(user_session: Session) -> None:
    user_session.add(UserRow(
        username="learner-account",
        hashed_password="learner-hash",
        role="viewer",
    ))
    user_session.commit()

    result = seed_users(user_session, ADMIN_PASSWORD, VIEWER_PASSWORD)
    user_session.commit()

    assert result == (2, 0, 3)
    assert user_session.scalar(select(UserRow).where(UserRow.username == "learner-account")) is not None


@pytest.mark.parametrize("passwords", [
    ("short", VIEWER_PASSWORD),
    (ADMIN_PASSWORD, "short"),
])
def test_seed_users_rejects_short_passwords_without_inserting(
    user_session: Session, passwords: tuple[str, str]
) -> None:
    with pytest.raises(ValueError, match="at least 12 characters"):
        seed_users(user_session, *passwords)
    assert user_session.scalars(select(UserRow)).all() == []


def test_seed_users_rejects_same_password_for_both_roles(user_session: Session) -> None:
    with pytest.raises(ValueError, match="must be different"):
        seed_users(user_session, ADMIN_PASSWORD, ADMIN_PASSWORD)
    assert user_session.scalars(select(UserRow)).all() == []