"""Made Email Non Unique

Revision ID: 03e56fc984ec
Revises:
Create Date: 2026-02-26 10:14:57.983658

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "03e56fc984ec"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "avatars",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "icons",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_icons_id"), "icons", ["id"], unique=False)
    op.create_table(
        "levels",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("level_number", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("required_xp", sa.Integer(), nullable=False),
        sa.Column(
            "level_category",
            sa.Enum(
                "STRAY",
                "UNBLOODED",
                "BLOODED",
                "VETERAN",
                "ELITE",
                "ALPHA",
                "APEX",
                "OVERLORD",
                "ANCIENT",
                "TITAN",
                name="levelcategory",
            ),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("level_number"),
    )
    op.create_table(
        "units",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("min_value", sa.Float(), nullable=False),
        sa.Column("max_value", sa.Float(), nullable=False),
        sa.Column("step_size", sa.Float(), nullable=True),
        sa.Column("abbreviation", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("icon_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["icon_id"],
            ["icons.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("first_name", sa.Text(), nullable=False),
        sa.Column("last_name", sa.Text(), nullable=True),
        sa.Column("username", sa.Text(), nullable=True),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column(
            "account_type", sa.Enum("ADMIN", "USER", "MOD", name="accounttype"), nullable=True
        ),
        sa.Column(
            "account_status",
            sa.Enum("ACTIVE", "INACTIVE", "DELETED", "SUSPENDED", name="accountstatus"),
            nullable=True,
        ),
        sa.Column("avatar_id", sa.Uuid(), nullable=True),
        sa.Column("country_code", sa.String(length=2), nullable=True),
        sa.Column("email_verification_token", sa.Text(), nullable=True),
        sa.Column("email_verified", sa.Boolean(), nullable=True),
        sa.Column("password_reset_token", sa.Text(), nullable=True),
        sa.Column("xp_points", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()", nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default="now()", nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["avatar_id"],
            ["avatars.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_country_code"), "users", ["country_code"], unique=False)
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=False)
    op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)
    op.create_index(op.f("ix_users_username"), "users", ["username"], unique=True)
    op.create_table(
        "follows",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("follower_id", sa.Uuid(), nullable=True),
        sa.Column("following_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["follower_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["following_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("follower_id", "following_id", name="following_follower_uc"),
    )
    op.create_index(op.f("ix_follows_follower_id"), "follows", ["follower_id"], unique=False)
    op.create_index(op.f("ix_follows_following_id"), "follows", ["following_id"], unique=False)
    op.create_table(
        "goals",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column(
            "publishing_type",
            sa.Enum("PRIVATE", "PUBLIC", "FRIENDS", name="publishingtype"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()", nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_goals_id"), "goals", ["id"], unique=False)
    op.create_index(op.f("ix_goals_user_id"), "goals", ["user_id"], unique=False)
    op.create_table(
        "habit_templates",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "habit_type",
            sa.Enum("POSITIVE", "NEGATIVE", "NEUTRAL", name="habittype"),
            nullable=True,
        ),
        sa.Column("is_approved", sa.Boolean(), nullable=True),
        sa.Column("icon_id", sa.Uuid(), nullable=True),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
        ),
        sa.ForeignKeyConstraint(
            ["creator_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["icon_id"],
            ["icons.id"],
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"],
            ["units.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_habit_templates_category_id"), "habit_templates", ["category_id"], unique=False
    )
    op.create_index(op.f("ix_habit_templates_id"), "habit_templates", ["id"], unique=False)
    op.create_table(
        "social_profiles",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_social_profiles_user_id"), "social_profiles", ["user_id"], unique=False
    )
    op.create_table(
        "tasks",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=True),
        sa.Column(
            "publishing_type",
            sa.Enum("PRIVATE", "PUBLIC", "FRIENDS", name="publishingtype"),
            nullable=True,
        ),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tasks_id"), "tasks", ["id"], unique=False)
    op.create_index(op.f("ix_tasks_user_id"), "tasks", ["user_id"], unique=False)
    op.create_table(
        "user_interests",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("user_id", "category_id"),
        sa.UniqueConstraint("user_id", "category_id", name="user_category_uc"),
    )
    op.create_index(
        op.f("ix_user_interests_category_id"), "user_interests", ["category_id"], unique=False
    )
    op.create_index(op.f("ix_user_interests_user_id"), "user_interests", ["user_id"], unique=False)
    op.create_table(
        "habit_loggings",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status", sa.Enum("COMPLETE", "INCOMPLETE", "SKIPPED", name="status"), nullable=True
        ),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("date", sa.Date(), server_default=sa.text("CURRENT_DATE"), nullable=False),
        sa.Column("log_note", sa.Text(), nullable=True),
        sa.Column("logged_at", sa.DateTime(timezone=True), server_default="now()", nullable=True),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["habit_templates.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("template_id", "user_id", "date", name="template_user_date_uc"),
    )
    op.create_index(
        op.f("ix_habit_loggings_template_id"), "habit_loggings", ["template_id"], unique=False
    )
    op.create_index(op.f("ix_habit_loggings_user_id"), "habit_loggings", ["user_id"], unique=False)
    op.create_table(
        "user_habits",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "publishing_type",
            sa.Enum("PRIVATE", "PUBLIC", "FRIENDS", name="publishingtype"),
            nullable=True,
        ),
        sa.Column("target_value", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=True),
        sa.Column(
            "target_type", sa.Enum("WEEKLY", "MONTHLY", "DAILY", name="targettype"), nullable=True
        ),
        sa.Column("current_streak_count", sa.Integer(), nullable=False),
        sa.Column("longest_streak_count", sa.Integer(), nullable=False),
        sa.Column("current_streak_start_date", sa.Date(), nullable=True),
        sa.Column("last_logged_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()", nullable=True),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["habit_templates.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("template_id", "user_id", name="template_user_uc"),
    )
    op.create_index(
        op.f("ix_user_habits_template_id"), "user_habits", ["template_id"], unique=False
    )
    op.create_index(op.f("ix_user_habits_user_id"), "user_habits", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_user_habits_user_id"), table_name="user_habits")
    op.drop_index(op.f("ix_user_habits_template_id"), table_name="user_habits")
    op.drop_table("user_habits")
    op.drop_index(op.f("ix_habit_loggings_user_id"), table_name="habit_loggings")
    op.drop_index(op.f("ix_habit_loggings_template_id"), table_name="habit_loggings")
    op.drop_table("habit_loggings")
    op.drop_index(op.f("ix_user_interests_user_id"), table_name="user_interests")
    op.drop_index(op.f("ix_user_interests_category_id"), table_name="user_interests")
    op.drop_table("user_interests")
    op.drop_index(op.f("ix_tasks_user_id"), table_name="tasks")
    op.drop_index(op.f("ix_tasks_id"), table_name="tasks")
    op.drop_table("tasks")
    op.drop_index(op.f("ix_social_profiles_user_id"), table_name="social_profiles")
    op.drop_table("social_profiles")
    op.drop_index(op.f("ix_habit_templates_id"), table_name="habit_templates")
    op.drop_index(op.f("ix_habit_templates_category_id"), table_name="habit_templates")
    op.drop_table("habit_templates")
    op.drop_index(op.f("ix_goals_user_id"), table_name="goals")
    op.drop_index(op.f("ix_goals_id"), table_name="goals")
    op.drop_table("goals")
    op.drop_index(op.f("ix_follows_following_id"), table_name="follows")
    op.drop_index(op.f("ix_follows_follower_id"), table_name="follows")
    op.drop_table("follows")
    op.drop_index(op.f("ix_users_username"), table_name="users")
    op.drop_index(op.f("ix_users_id"), table_name="users")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_index(op.f("ix_users_country_code"), table_name="users")
    op.drop_table("users")
    op.drop_table("categories")
    op.drop_table("units")
    op.drop_table("levels")
    op.drop_index(op.f("ix_icons_id"), table_name="icons")
    op.drop_table("icons")
    op.drop_table("avatars")
    for enum_name in (
        "targettype",
        "status",
        "habittype",
        "publishingtype",
        "accountstatus",
        "accounttype",
        "levelcategory",
    ):
        op.execute(f"DROP TYPE IF EXISTS {enum_name}")
