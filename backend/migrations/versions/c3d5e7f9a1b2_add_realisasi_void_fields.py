"""add realisasi void fields and CANCELLED status

Revision ID: c3d5e7f9a1b2
Revises: b2c4d6e8f0a1
Create Date: 2026-11-26 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "c3d5e7f9a1b2"
down_revision = "b2c4d6e8f0a1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing_cols = {col["name"] for col in inspector.get_columns("realisasi")}

    if "void_reason" not in existing_cols:
        op.add_column("realisasi", sa.Column("void_reason", sa.Text(), nullable=True))

    if "voided_by" not in existing_cols:
        op.add_column(
            "realisasi",
            sa.Column("voided_by", sa.Uuid(), sa.ForeignKey("app_user.id"), nullable=True),
        )

    if "voided_at" not in existing_cols:
        op.add_column(
            "realisasi",
            sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        )

    # Drop old status check and recreate with CANCELLED included
    constraints = {c["name"] for c in inspector.get_check_constraints("realisasi")}
    if "realisasi_status_check" in constraints:
        op.drop_constraint("realisasi_status_check", "realisasi", type_="check")

    op.create_check_constraint(
        "realisasi_status_check",
        "realisasi",
        "status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED','CANCELLED')",
    )


def downgrade() -> None:
    bind = op.get_bind()

    # Move CANCELLED rows to REJECTED before removing the status value
    bind.execute(
        sa.text("UPDATE realisasi SET status = 'REJECTED' WHERE status = 'CANCELLED'")
    )

    inspector = sa.inspect(bind)
    constraints = {c["name"] for c in inspector.get_check_constraints("realisasi")}
    if "realisasi_status_check" in constraints:
        op.drop_constraint("realisasi_status_check", "realisasi", type_="check")

    op.create_check_constraint(
        "realisasi_status_check",
        "realisasi",
        "status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED')",
    )

    existing_cols = {col["name"] for col in inspector.get_columns("realisasi")}
    if "voided_at" in existing_cols:
        op.drop_column("realisasi", "voided_at")
    if "voided_by" in existing_cols:
        op.drop_column("realisasi", "voided_by")
    if "void_reason" in existing_cols:
        op.drop_column("realisasi", "void_reason")
