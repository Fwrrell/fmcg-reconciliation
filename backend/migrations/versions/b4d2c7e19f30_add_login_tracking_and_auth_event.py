"""add login tracking columns and auth_event

Revision ID: b4d2c7e19f30
Revises: 3a9090ac2389
Create Date: 2026-11-06

"""

from alembic import op
import sqlalchemy as sa


revision = "b4d2c7e19f30"
down_revision = "3a9090ac2389"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    _add_missing_user_columns(inspector)

    if "auth_event" not in inspector.get_table_names():
        _create_auth_event_table()

    _create_missing_auth_event_indexes(inspector)


def _add_missing_user_columns(inspector: sa.Inspector) -> None:
    existing = {column["name"] for column in inspector.get_columns("app_user")}

    if "token_version" not in existing:
        op.add_column(
            "app_user",
            sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
        )

    if "failed_login_count" not in existing:
        op.add_column(
            "app_user",
            sa.Column(
                "failed_login_count", sa.Integer(), nullable=False, server_default="0"
            ),
        )

    if "locked_until" not in existing:
        op.add_column(
            "app_user",
            sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        )

    if "last_login_at" not in existing:
        op.add_column(
            "app_user",
            sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "must_change_password" not in existing:
        op.add_column(
            "app_user",
            sa.Column(
                "must_change_password",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        )


def _create_auth_event_table() -> None:
    op.create_table(
        "auth_event",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("username_attempted", sa.String(length=120), nullable=True),
        sa.Column("division_id", sa.Uuid(), nullable=True),
        sa.Column("ip", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("request_id", sa.String(length=100), nullable=True),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_auth_event_ts", "auth_event", ["ts"])
    op.create_index("ix_auth_event_user_id", "auth_event", ["user_id"])


def _create_missing_auth_event_indexes(inspector: sa.Inspector) -> None:
    existing = {index["name"] for index in inspector.get_indexes("auth_event")}

    if "ix_auth_event_ts" not in existing:
        op.create_index("ix_auth_event_ts", "auth_event", ["ts"])

    if "ix_auth_event_user_id" not in existing:
        op.create_index("ix_auth_event_user_id", "auth_event", ["user_id"])


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    existing_indexes = {index["name"] for index in inspector.get_indexes("auth_event")}

    if "ix_auth_event_user_id" in existing_indexes:
        op.drop_index("ix_auth_event_user_id", table_name="auth_event")

    if "ix_auth_event_ts" in existing_indexes:
        op.drop_index("ix_auth_event_ts", table_name="auth_event")

    if "auth_event" in inspector.get_table_names():
        op.drop_table("auth_event")

    existing_columns = {column["name"] for column in inspector.get_columns("app_user")}

    for column_name in (
        "must_change_password",
        "last_login_at",
        "locked_until",
        "failed_login_count",
        "token_version",
    ):
        if column_name in existing_columns:
            op.drop_column("app_user", column_name)
