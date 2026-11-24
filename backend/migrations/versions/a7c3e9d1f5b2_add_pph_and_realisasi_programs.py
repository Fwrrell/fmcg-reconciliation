"""add pph_rate/amount to promo_entri and create realisasi_program table

Revision ID: a7c3e9d1f5b2
Revises: f2a3b4c5d6e7
Create Date: 2026-11-24 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "a7c3e9d1f5b2"
down_revision = "f2a3b4c5d6e7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    existing_entri_cols = {col["name"] for col in inspector.get_columns("promo_entri")}
    if "pph_rate" not in existing_entri_cols:
        op.add_column(
            "promo_entri",
            sa.Column("pph_rate", sa.Numeric(precision=5, scale=2), nullable=True),
        )
    if "pph_amount" not in existing_entri_cols:
        op.add_column(
            "promo_entri",
            sa.Column("pph_amount", sa.Numeric(precision=18, scale=2), nullable=True),
        )

    tables = set(inspector.get_table_names())
    if "realisasi_program" not in tables:
        op.create_table(
            "realisasi_program",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("realisasi_id", sa.Uuid(), nullable=False),
            sa.Column("division_id", sa.Uuid(), nullable=False),
            sa.Column("promo_id", sa.Uuid(), nullable=False),
            sa.Column("nominal", sa.Numeric(precision=18, scale=2), nullable=False),
            sa.Column("is_primary", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(
                ["realisasi_id"], ["realisasi.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
            sa.ForeignKeyConstraint(["promo_id"], ["promo.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint("nominal > 0", name="realisasi_program_nominal_check"),
            sa.UniqueConstraint(
                "realisasi_id",
                "promo_id",
                name="uq_realisasi_program_realisasi_promo",
            ),
        )
        op.create_index(
            "ix_realisasi_program_realisasi_id",
            "realisasi_program",
            ["realisasi_id"],
        )
        op.create_index(
            "ix_realisasi_program_division_id",
            "realisasi_program",
            ["division_id"],
        )
        op.create_index(
            "ix_realisasi_program_promo_id",
            "realisasi_program",
            ["promo_id"],
        )


def downgrade() -> None:
    op.drop_table("realisasi_program")
    op.drop_column("promo_entri", "pph_amount")
    op.drop_column("promo_entri", "pph_rate")
