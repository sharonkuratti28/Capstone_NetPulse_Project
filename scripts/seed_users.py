import os

from dotenv import load_dotenv
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import ENV_FILE
from app.db.database import SessionLocal
from app.db.models import UserRow
from app.security import hash_password


DEMO_USERS = (
    ("netpulse-admin", "admin"),
    ("netpulse-viewer", "viewer"),
)
MIN_PASSWORD_LENGTH = 12


def seed_users(
    session: Session,
    admin_password: str,
    viewer_password: str,
) -> tuple[int, int, int]:
    passwords = (admin_password, viewer_password)
    if any(len(password) < MIN_PASSWORD_LENGTH for password in passwords):
        raise ValueError(f"Demo passwords must be at least {MIN_PASSWORD_LENGTH} characters")
    if admin_password == viewer_password:
        raise ValueError("Demo Admin and Viewer passwords must be different")

    created_count = 0
    existing_count = 0
    for (username, role), password in zip(DEMO_USERS, passwords, strict=True):
        existing = session.scalar(select(UserRow).where(UserRow.username == username))
        if existing is not None:
            existing_count += 1
            continue
        session.add(UserRow(
            username=username,
            hashed_password=hash_password(password),
            role=role,
            is_active=True,
        ))
        created_count += 1

    session.flush()
    total_count = session.scalar(select(func.count(UserRow.user_id))) or 0
    return created_count, existing_count, int(total_count or 0)


def main() -> None:
    load_dotenv(ENV_FILE)
    admin_password = os.getenv("DEMO_ADMIN_PASSWORD", "")
    viewer_password = os.getenv("DEMO_VIEWER_PASSWORD", "")
    if not admin_password or not viewer_password:
        raise SystemExit(
            "Set DEMO_ADMIN_PASSWORD and DEMO_VIEWER_PASSWORD in the ignored local .env file."
        )

    with SessionLocal.begin() as session:
        created, existing, total = seed_users(session, admin_password, viewer_password)
    print(f"Created: {created}; already existed: {existing}; current total users: {total}")


if __name__ == "__main__":
    main()