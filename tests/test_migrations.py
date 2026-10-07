import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from _db import ADMIN_URL, drop_database

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def scratch_url():
    name = f"upfler_mig_{uuid.uuid4().hex[:8]}"
    admin = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
    yield ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"
    drop_database(admin, name)
    admin.dispose()


def _alembic(url: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=ROOT,
        env={**os.environ, "DATABASE_URL": url},
        capture_output=True,
        text=True,
    )


def _enum_types(url: str) -> list[str]:
    engine = sa.create_engine(url)
    try:
        with engine.connect() as conn:
            return list(
                conn.execute(
                    sa.text(
                        "SELECT t.typname FROM pg_type t "
                        "JOIN pg_namespace n ON n.oid = t.typnamespace "
                        "WHERE n.nspname = 'public' AND t.typtype = 'e'"
                    )
                ).scalars()
            )
    finally:
        engine.dispose()


def test_migrations_match_models_and_round_trip(scratch_url):
    upgrade = _alembic(scratch_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stderr

    check = _alembic(scratch_url, "check")
    assert check.returncode == 0, check.stderr + check.stdout

    downgrade = _alembic(scratch_url, "downgrade", "base")
    assert downgrade.returncode == 0, downgrade.stderr
    assert _enum_types(scratch_url) == []

    again = _alembic(scratch_url, "upgrade", "head")
    assert again.returncode == 0, again.stderr
