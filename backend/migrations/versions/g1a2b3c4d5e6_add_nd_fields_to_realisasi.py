"""add no_nd and total_pembanding fields to realisasi

Revision ID: g1a2b3c4d5e6
Revises: f8a1b2c3d4e5
Create Date: 2026-12-01 12:20:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "g1a2b3c4d5e6"
down_revision = "f8a1b2c3d4e5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    realisasi_cols = {col["name"] for col in inspector.get_columns("realisasi")}
    realisasi_indexes = {idx["name"] for idx in inspector.get_indexes("realisasi")}

    if "no_nd" not in realisasi_cols:
        op.add_column("realisasi", sa.Column("no_nd", sa.String(length=100), nullable=True))
    if "total_pembanding" not in realisasi_cols:
        op.add_column(
            "realisasi",
            sa.Column("total_pembanding", sa.Numeric(precision=18, scale=2), nullable=True),
        )
    if "ix_realisasi_no_nd" not in realisasi_indexes:
        op.create_index("ix_realisasi_no_nd", "realisasi", ["no_nd"])

    baris_cols = {col["name"] for col in inspector.get_columns("realisasi_baris")}
    baris_indexes = {idx["name"] for idx in inspector.get_indexes("realisasi_baris")}

    if "no_nd" not in baris_cols:
        op.add_column("realisasi_baris", sa.Column("no_nd", sa.String(length=100), nullable=True))
    if "ix_realisasi_baris_no_nd" not in baris_indexes:
        op.create_index("ix_realisasi_baris_no_nd", "realisasi_baris", ["no_nd"])


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    baris_cols = {col["name"] for col in inspector.get_columns("realisasi_baris")}
    baris_indexes = {idx["name"] for idx in inspector.get_indexes("realisasi_baris")}
    if "ix_realisasi_baris_no_nd" in baris_indexes:
        op.drop_index("ix_realisasi_baris_no_nd", table_name="realisasi_baris")
    if "no_nd" in baris_cols:
        op.drop_column("realisasi_baris", "no_nd")

    realisasi_cols = {col["name"] for col in inspector.get_columns("realisasi")}
    realisasi_indexes = {idx["name"] for idx in inspector.get_indexes("realisasi")}
    if "ix_realisasi_no_nd" in realisasi_indexes:
        op.drop_index("ix_realisasi_no_nd", table_name="realisasi")
    if "total_pembanding" in realisasi_cols:
        op.drop_column("realisasi", "total_pembanding")
    if "no_nd" in realisasi_cols:
        op.drop_column("realisasi", "no_nd")
