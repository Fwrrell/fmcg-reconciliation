"""add manual nomor faktur and ND settlement fields to realisasi_nd

Revision ID: n7a8b9c0d1e2
Revises: m6f7a8b9c0d1
Create Date: 2026-12-25 10:35:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "n7a8b9c0d1e2"
down_revision = "m6f7a8b9c0d1"
branch_labels = None
depends_on = None


def _column_names(inspector, table_name: str) -> set[str]:
    return {col["name"] for col in inspector.get_columns(table_name)}


def _index_names(inspector, table_name: str) -> set[str]:
    return {idx["name"] for idx in inspector.get_indexes(table_name)}


def _check_names(inspector, table_name: str) -> set[str]:
    return {chk["name"] for chk in inspector.get_check_constraints(table_name)}


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = _column_names(inspector, "realisasi_nd")
    indexes = _index_names(inspector, "realisasi_nd")
    checks = _check_names(inspector, "realisasi_nd")

    if "nomor_faktur" not in cols:
        op.add_column(
            "realisasi_nd",
            sa.Column("nomor_faktur", sa.String(length=100), nullable=True),
        )
    if "ix_realisasi_nd_nomor_faktur" not in indexes:
        op.create_index(
            "ix_realisasi_nd_nomor_faktur",
            "realisasi_nd",
            ["nomor_faktur"],
            unique=False,
        )
    if "tanggal_pelunasan_nd" not in cols:
        op.add_column(
            "realisasi_nd",
            sa.Column("tanggal_pelunasan_nd", sa.Date(), nullable=True),
        )
    if "rupiah_pelunasan_nd" not in cols:
        op.add_column(
            "realisasi_nd",
            sa.Column("rupiah_pelunasan_nd", sa.Numeric(precision=18, scale=2), nullable=True),
        )
    if "realisasi_nd_rupiah_pelunasan_check" not in checks:
        op.create_check_constraint(
            "realisasi_nd_rupiah_pelunasan_check",
            "realisasi_nd",
            "rupiah_pelunasan_nd IS NULL OR rupiah_pelunasan_nd >= 0",
        )


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = _column_names(inspector, "realisasi_nd")
    indexes = _index_names(inspector, "realisasi_nd")
    checks = _check_names(inspector, "realisasi_nd")

    if "realisasi_nd_rupiah_pelunasan_check" in checks:
        op.drop_constraint(
            "realisasi_nd_rupiah_pelunasan_check",
            "realisasi_nd",
            type_="check",
        )
    if "rupiah_pelunasan_nd" in cols:
        op.drop_column("realisasi_nd", "rupiah_pelunasan_nd")
    if "tanggal_pelunasan_nd" in cols:
        op.drop_column("realisasi_nd", "tanggal_pelunasan_nd")
    if "ix_realisasi_nd_nomor_faktur" in indexes:
        op.drop_index("ix_realisasi_nd_nomor_faktur", table_name="realisasi_nd")
    if "nomor_faktur" in cols:
        op.drop_column("realisasi_nd", "nomor_faktur")
