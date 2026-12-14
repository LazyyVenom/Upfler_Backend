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


def test_finite_migration_repairs_non_finite_rows(scratch_url):
    assert _alembic(scratch_url, "upgrade", "a1c0e5f00112").returncode == 0
    engine = sa.create_engine(scratch_url)
    try:
        with engine.begin() as conn:
            user_id = conn.execute(
                sa.text(
                    "INSERT INTO users (username, email, first_name) "
                    "VALUES ('inf', 'inf@example.com', 'Inf') RETURNING id"
                )
            ).scalar_one()
            tracker_id = conn.execute(
                sa.text(
                    "INSERT INTO progress_trackers (user_id, title, current_value, target_value) "
                    "VALUES (:user_id, 't', 'Infinity', 'NaN') RETURNING id"
                ),
                {"user_id": user_id},
            ).scalar_one()
            conn.execute(
                sa.text(
                    "INSERT INTO progress_tracker_entries (tracker_id, amount) "
                    "VALUES (:tracker_id, '-Infinity')"
                ),
                {"tracker_id": tracker_id},
            )
        upgrade = _alembic(scratch_url, "upgrade", "head")
        assert upgrade.returncode == 0, upgrade.stderr
        with engine.connect() as conn:
            tracker = conn.execute(
                sa.text("SELECT current_value, target_value FROM progress_trackers")
            ).one()
            assert tuple(tracker) == (0, 1)
            assert (
                conn.execute(sa.text("SELECT amount FROM progress_tracker_entries")).scalar() == 0
            )
        with engine.begin() as conn, pytest.raises(sa.exc.IntegrityError):
            conn.execute(sa.text("UPDATE progress_trackers SET current_value = 'Infinity'"))
    finally:
        engine.dispose()


def test_upgrade_tolerates_legacy_schema_drift(scratch_url):
    assert _alembic(scratch_url, "upgrade", "a1c0e5f00109").returncode == 0
    engine = sa.create_engine(scratch_url)
    try:
        with engine.begin() as conn:
            for statement in (
                "ALTER TABLE users DROP CONSTRAINT users_avatar_id_fkey",
                "ALTER TABLE users DROP COLUMN avatar_id",
                "ALTER TABLE avatar_assets ALTER COLUMN tier DROP DEFAULT",
                "ALTER TABLE avatar_assets ALTER COLUMN required_value DROP DEFAULT",
                "ALTER TABLE avatar_assets ALTER COLUMN is_active DROP DEFAULT",
                "ALTER TABLE posts ALTER COLUMN publishing_type DROP DEFAULT",
                "ALTER TABLE user_avatars ALTER COLUMN version DROP DEFAULT",
                "ALTER TABLE learnings ALTER COLUMN updated_at DROP NOT NULL",
                "ALTER TABLE user_interests RENAME CONSTRAINT user_category_uc "
                "TO user_interests_pkey",
            ):
                conn.execute(sa.text(statement))
    finally:
        engine.dispose()

    upgrade = _alembic(scratch_url, "upgrade", "head")
    assert upgrade.returncode == 0, upgrade.stderr

    check = _alembic(scratch_url, "check")
    assert check.returncode == 0, check.stderr + check.stdout

    engine = sa.create_engine(scratch_url)
    try:
        inspector = sa.inspect(engine)
        assert inspector.get_pk_constraint("user_interests")["name"] == "user_category_uc"
        defaults = {
            column["name"]: column["default"] for column in inspector.get_columns("avatar_assets")
        }
        assert defaults["is_active"] == "true"
    finally:
        engine.dispose()


def _report_targets(url: str) -> list[str]:
    engine = sa.create_engine(url)
    try:
        with engine.connect() as conn:
            return list(
                conn.execute(
                    sa.text("SELECT unnest(enum_range(NULL::reporttargettype))::text")
                ).scalars()
            )
    finally:
        engine.dispose()


def test_comments_migration_adds_and_removes_comment_reports(scratch_url):
    assert _alembic(scratch_url, "upgrade", "head").returncode == 0
    assert _report_targets(scratch_url) == ["POST", "USER", "COMMENT"]
    engine = sa.create_engine(scratch_url)
    try:
        indexes = {
            index["name"]: index for index in sa.inspect(engine).get_indexes("notifications")
        }
        mention_index = indexes["ix_notifications_mention_entity"]
        assert mention_index["column_names"] == ["entity_key"]
        assert "MENTION" in mention_index["dialect_options"]["postgresql_where"]
        with engine.begin() as conn:
            user_id = conn.execute(
                sa.text(
                    "INSERT INTO users (username, email, first_name) "
                    "VALUES ('cm', 'cm@example.com', 'Cm') RETURNING id"
                )
            ).scalar_one()
            conn.execute(
                sa.text(
                    "INSERT INTO reports (reporter_id, target_type, target_id, reason) "
                    "VALUES (:u, 'COMMENT', gen_random_uuid(), 'SPAM'), "
                    "(:u, 'POST', gen_random_uuid(), 'SPAM')"
                ),
                {"u": user_id},
            )
    finally:
        engine.dispose()

    downgrade = _alembic(scratch_url, "downgrade", "a1c0e5f00128")
    assert downgrade.returncode == 0, downgrade.stderr
    assert _report_targets(scratch_url) == ["POST", "USER"]
    engine = sa.create_engine(scratch_url)
    try:
        with engine.connect() as conn:
            assert conn.execute(sa.text("SELECT count(*) FROM reports")).scalar() == 1
            assert not sa.inspect(conn).has_table("post_comments")
            assert "ix_notifications_mention_entity" not in {
                index["name"] for index in sa.inspect(conn).get_indexes("notifications")
            }
    finally:
        engine.dispose()
    assert _alembic(scratch_url, "upgrade", "head").returncode == 0


def test_hardening_migrations_strip_snapshots_and_backfill(scratch_url):
    assert _alembic(scratch_url, "upgrade", "a1c0e5f00132").returncode == 0
    engine = sa.create_engine(scratch_url)
    try:
        with engine.begin() as conn:
            user_id = conn.execute(
                sa.text(
                    "INSERT INTO users (username, email, first_name, email_verified, account_status) "
                    "VALUES ('mig', 'mig@example.com', 'Mig', false, 'ACTIVE') RETURNING id"
                )
            ).scalar_one()
            post_id = conn.execute(
                sa.text(
                    "INSERT INTO posts (user_id, content, publishing_type) "
                    "VALUES (:user_id, 'p', 'PUBLIC') RETURNING id"
                ),
                {"user_id": user_id},
            ).scalar_one()
            for title, kind, deleted in (
                ("open", "PUBLIC", False),
                ("hidden", "PRIVATE", False),
                ("gone", "PUBLIC", True),
            ):
                learning_id = conn.execute(
                    sa.text(
                        "INSERT INTO learnings (user_id, title, takeaway, publishing_type, "
                        "deleted_at) VALUES (:user_id, :title, 'secret', :kind, "
                        "CASE WHEN :deleted THEN now() END) RETURNING id"
                    ),
                    {"user_id": user_id, "title": title, "kind": kind, "deleted": deleted},
                ).scalar_one()
                conn.execute(
                    sa.text(
                        "INSERT INTO post_attachments (post_id, attachment_type, learning_id, "
                        "snapshot_data) VALUES (:post_id, 'LEARNING', :learning_id, "
                        "jsonb_build_object('title', CAST(:title AS text), 'takeaway', 'secret'))"
                    ),
                    {"post_id": post_id, "learning_id": learning_id, "title": title},
                )
        upgrade = _alembic(scratch_url, "upgrade", "head")
        assert upgrade.returncode == 0, upgrade.stderr
        with engine.connect() as conn:
            snapshots = dict(
                conn.execute(
                    sa.text(
                        "SELECT l.title, pa.snapshot_data FROM post_attachments pa "
                        "JOIN learnings l ON l.id = pa.learning_id"
                    )
                ).all()
            )
            assert snapshots["open"] == {"title": "open", "takeaway": "secret"}
            unavailable = {"title": None, "takeaway": None, "category": None, "unavailable": True}
            assert snapshots["hidden"] == unavailable
            assert snapshots["gone"] == unavailable
            assert conn.execute(sa.text("SELECT email FROM users")).scalar() == "mig@example.com"
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (username, email, first_name, email_verified, account_status) "
                    "VALUES ('mig2', 'MIG@example.com', 'Mig', false, 'ACTIVE'), "
                    "('mig3', NULL, 'Mig', false, 'ACTIVE')"
                )
            )
        downgrade = _alembic(scratch_url, "downgrade", "a1c0e5f00133")
        assert downgrade.returncode == 0, downgrade.stderr
        with engine.connect() as conn:
            emails = dict(conn.execute(sa.text("SELECT username, email FROM users")).all())
            assert emails["mig"] == "mig@example.com"
            assert emails["mig2"].startswith("released+")
            assert emails["mig3"].startswith("released+")
    finally:
        engine.dispose()
