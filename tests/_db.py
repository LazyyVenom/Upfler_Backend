import os
import time
import warnings

import sqlalchemy as sa

ADMIN_URL = os.environ.get(
    "TEST_ADMIN_DATABASE_URL", "postgresql://probe:probe@127.0.0.1:5432/postgres"
)


def drop_database(admin: sa.Engine, name: str, attempts: int = 5) -> None:
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            with admin.connect() as conn:
                exists = conn.execute(
                    sa.text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}
                ).scalar()
                if not exists:
                    return
                conn.execute(
                    sa.text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = :name AND pid <> pg_backend_pid()"
                    ),
                    {"name": name},
                )
                conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
                return
        except sa.exc.DBAPIError as error:
            last_error = error
            time.sleep(0.5 * (attempt + 1))
    warnings.warn(f"could not drop test database {name}: {last_error}", stacklevel=2)
