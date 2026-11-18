"""add password_token and login_rate_limit

Revision ID: e1f8a2b3c4d5
Revises: c7a1f0b2d3e4
Create Date: 2026-11-18 20:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "e1f8a2b3c4d5"
down_revision = "c7a1f0b2d3e4"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "password_token",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["app_user.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("password_token", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_password_token_user_id"), ["user_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_password_token_token_hash"), ["token_hash"], unique=True)

    op.create_table(
        "login_rate_limit",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("ip", sa.String(length=45), nullable=False),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.String(length=20), nullable=False, server_default="FAILURE"),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("login_rate_limit", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_login_rate_limit_ip"), ["ip"], unique=False)
        batch_op.create_index(batch_op.f("ix_login_rate_limit_attempted_at"), ["attempted_at"], unique=False)


def downgrade():
    with op.batch_alter_table("login_rate_limit", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_login_rate_limit_attempted_at"))
        batch_op.drop_index(batch_op.f("ix_login_rate_limit_ip"))
    op.drop_table("login_rate_limit")

    with op.batch_alter_table("password_token", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_password_token_token_hash"))
        batch_op.drop_index(batch_op.f("ix_password_token_user_id"))
    op.drop_table("password_token")
