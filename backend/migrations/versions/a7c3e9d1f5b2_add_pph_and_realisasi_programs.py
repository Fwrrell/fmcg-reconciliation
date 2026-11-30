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


def _create_realisasi(inspector) -> None:
    if inspector.has_table("realisasi"):
        return

    op.create_table(
        "realisasi",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("promo_id", sa.Uuid(), nullable=False),
        sa.Column("periode_month", sa.String(length=7), nullable=False),
        sa.Column("tgl_input", sa.Date(), nullable=False),
        sa.Column("kategori", sa.String(length=50), nullable=False),
        sa.Column("sumber", sa.String(length=20), nullable=False),
        sa.Column("import_batch_id", sa.Uuid(), nullable=True),
        sa.Column("total_bruto", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("porsi_principal", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("porsi_distributor", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("is_ppn_included", sa.Boolean(), nullable=False),
        sa.Column("ppn_rate", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("dpp", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("ppn_amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("pph_rate", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("pph_amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("total_net", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("has_baris", sa.Boolean(), nullable=False),
        sa.Column("is_claimable", sa.Boolean(), nullable=False),
        sa.Column("is_locked", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("catatan", sa.Text(), nullable=True),
        sa.Column("reject_reason", sa.Text(), nullable=True),
        sa.Column("koreksi_dari_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["promo_id"], ["promo.id"]),
        sa.ForeignKeyConstraint(["import_batch_id"], ["import_batch.id"]),
        sa.ForeignKeyConstraint(["koreksi_dari_id"], ["realisasi.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["app_user.id"]),
        sa.ForeignKeyConstraint(["approved_by"], ["app_user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "kategori IN ('KWITANSI','DISKON_PRINCIPAL','DISKON_DISTRIBUTOR','BARANG','KAS','LAINNYA')",
            name="realisasi_kategori_check",
        ),
        sa.CheckConstraint(
            "sumber IN ('KWITANSI','IMPORT','MANUAL','LEGACY')",
            name="realisasi_sumber_check",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED')",
            name="realisasi_status_check",
        ),
    )
    op.create_index("ix_realisasi_division_id", "realisasi", ["division_id"])
    op.create_index("ix_realisasi_promo_id", "realisasi", ["promo_id"])


def _create_realisasi_baris(inspector) -> None:
    if inspector.has_table("realisasi_baris"):
        return

    op.create_table(
        "realisasi_baris",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("realisasi_id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("promo_id", sa.Uuid(), nullable=False),
        sa.Column("promo_entri_id", sa.Uuid(), nullable=True),
        sa.Column("no_invoice", sa.String(length=100), nullable=True),
        sa.Column("tgl_invoice", sa.Date(), nullable=True),
        sa.Column("outlet_code", sa.String(length=50), nullable=True),
        sa.Column("outlet_name", sa.String(length=255), nullable=True),
        sa.Column("salesman", sa.String(length=120), nullable=True),
        sa.Column("kode_principal", sa.String(length=100), nullable=True),
        sa.Column("jenis_dokumen", sa.String(length=50), nullable=True),
        sa.Column("nilai_bruto", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("porsi_principal", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("porsi_distributor", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("nilai_realisasi", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("nilai_pembanding", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("nilai_adjustment", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("basis_realisasi", sa.String(length=20), nullable=False),
        sa.Column("qty", sa.Numeric(precision=18, scale=3), nullable=True),
        sa.Column("satuan", sa.String(length=50), nullable=True),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("import_row_id", sa.Uuid(), nullable=True),
        sa.Column("catatan", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["realisasi_id"], ["realisasi.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["promo_id"], ["promo.id"]),
        sa.ForeignKeyConstraint(["promo_entri_id"], ["promo_entri.id"]),
        sa.ForeignKeyConstraint(["import_row_id"], ["import_row.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "import_row_id", name="realisasi_baris_import_row_id_key"
        ),
        sa.CheckConstraint(
            "basis_realisasi IN ('KWITANSI','ADJUSTMENT','DISKON','MANUAL')",
            name="realisasi_baris_basis_check",
        ),
    )
    op.create_index(
        "ix_realisasi_baris_division_id", "realisasi_baris", ["division_id"]
    )
    op.create_index(
        "ix_realisasi_baris_no_invoice", "realisasi_baris", ["no_invoice"]
    )
    op.create_index(
        "ix_realisasi_baris_promo_entri_id",
        "realisasi_baris",
        ["promo_entri_id"],
        unique=True,
    )
    op.create_index(
        "ix_realisasi_baris_promo_id", "realisasi_baris", ["promo_id"]
    )
    op.create_index(
        "ix_realisasi_baris_realisasi_id", "realisasi_baris", ["realisasi_id"]
    )


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    # realisasi and realisasi_baris are defined by the models but were never
    # created by an earlier revision. They must exist before realisasi_program
    # and its foreign keys are created below.
    _create_realisasi(inspector)
    _create_realisasi_baris(inspector)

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
