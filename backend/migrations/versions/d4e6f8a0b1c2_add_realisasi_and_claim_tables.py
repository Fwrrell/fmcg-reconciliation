"""add realisasi and claim tables

Revision ID: d4e6f8a0b1c2
Revises: c3d5e7f9a1b2
Create Date: 2026-11-30 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "d4e6f8a0b1c2"
down_revision = "c3d5e7f9a1b2"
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
        sa.Column("void_reason", sa.Text(), nullable=True),
        sa.Column("voided_by", sa.Uuid(), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["promo_id"], ["promo.id"]),
        sa.ForeignKeyConstraint(["import_batch_id"], ["import_batch.id"]),
        sa.ForeignKeyConstraint(["koreksi_dari_id"], ["realisasi.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["app_user.id"]),
        sa.ForeignKeyConstraint(["approved_by"], ["app_user.id"]),
        sa.ForeignKeyConstraint(["voided_by"], ["app_user.id"]),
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
            "status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED','CANCELLED')",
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


def _create_claim(inspector) -> None:
    if inspector.has_table("claim"):
        return

    op.create_table(
        "claim",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("no_claim", sa.String(length=100), nullable=False),
        sa.Column("no_claim_norm", sa.String(length=100), nullable=False),
        sa.Column("tgl_claim", sa.Date(), nullable=False),
        sa.Column("total_claim", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("is_ppn_included", sa.Boolean(), nullable=True),
        sa.Column("ppn_rate", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("dpp", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("ppn_amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("pph_rate", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("pph_amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("total_net", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("amount_approved", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("selisih", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("principal_status", sa.String(length=30), nullable=False),
        sa.Column("status_source", sa.String(length=255), nullable=True),
        sa.Column("tgl_pengajuan", sa.Date(), nullable=True),
        sa.Column("tgl_keputusan", sa.Date(), nullable=True),
        sa.Column("no_surat_tolakan", sa.String(length=100), nullable=True),
        sa.Column("tgl_surat_tolakan", sa.Date(), nullable=True),
        sa.Column("resi", sa.String(length=100), nullable=True),
        sa.Column("tgl_terima", sa.Date(), nullable=True),
        sa.Column("catatan", sa.Text(), nullable=True),
        sa.Column("principal_note", sa.Text(), nullable=True),
        sa.Column("sumber", sa.String(length=20), nullable=False),
        sa.Column("import_batch_id", sa.Uuid(), nullable=True),
        sa.Column("is_locked", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reject_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["app_user.id"]),
        sa.ForeignKeyConstraint(["approved_by"], ["app_user.id"]),
        sa.ForeignKeyConstraint(["import_batch_id"], ["import_batch.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "division_id", "no_claim_norm", name="uq_claim_div_no_norm"
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED')",
            name="claim_status_check",
        ),
        sa.CheckConstraint(
            "principal_status IN ('BELUM_DIAJUKAN','DIAJUKAN','DIVERIFIKASI','DISETUJUI','DITOLAK')",
            name="claim_principal_status_check",
        ),
        sa.CheckConstraint(
            "sumber IN ('IMPORT','MANUAL','LEGACY')",
            name="claim_sumber_check",
        ),
    )
    op.create_index("ix_claim_division_id", "claim", ["division_id"])
    op.create_index("ix_claim_no_claim_norm", "claim", ["no_claim_norm"])


def _create_claim_program(inspector) -> None:
    if inspector.has_table("claim_program"):
        return

    op.create_table(
        "claim_program",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("promo_id", sa.Uuid(), nullable=False),
        sa.Column("nominal", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claim.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["promo_id"], ["promo.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "claim_id", "promo_id", name="uq_claim_program_claim_promo"
        ),
        sa.CheckConstraint("nominal > 0", name="claim_program_nominal_positive"),
    )
    op.create_index("ix_claim_program_claim_id", "claim_program", ["claim_id"])
    op.create_index(
        "ix_claim_program_division_id", "claim_program", ["division_id"]
    )
    op.create_index("ix_claim_program_promo_id", "claim_program", ["promo_id"])


def _create_claim_baris(inspector) -> None:
    if inspector.has_table("claim_baris"):
        return

    op.create_table(
        "claim_baris",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("no_invoice", sa.String(length=100), nullable=True),
        sa.Column("tgl_invoice", sa.Date(), nullable=True),
        sa.Column("outlet_code", sa.String(length=50), nullable=True),
        sa.Column("outlet_name", sa.String(length=255), nullable=True),
        sa.Column("dpp_distributor", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("ppn_distributor", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("pph_distributor", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("dpp_outlet", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("ppn_outlet", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("pph_outlet", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("amount_diajukan", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("amount_approved", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("import_row_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claim.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["import_row_id"], ["import_row.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("import_row_id", name="claim_baris_import_row_id_key"),
    )
    op.create_index("ix_claim_baris_claim_id", "claim_baris", ["claim_id"])
    op.create_index("ix_claim_baris_division_id", "claim_baris", ["division_id"])
    op.create_index("ix_claim_baris_no_invoice", "claim_baris", ["no_invoice"])


def _create_claim_no_alias(inspector) -> None:
    if inspector.has_table("claim_no_alias"):
        return

    op.create_table(
        "claim_no_alias",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(length=50), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("code_norm", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claim.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "division_id", "source", "code_norm", name="uq_claim_alias_source_code"
        ),
        sa.CheckConstraint(
            "source IN ('PRINCIPAL_TRANS','DISTRIBUTOR_CLAIM','SAP_DOC','DMS_CLAIM','LEGACY')",
            name="claim_alias_source_check",
        ),
    )
    op.create_index("ix_claim_no_alias_claim_id", "claim_no_alias", ["claim_id"])
    op.create_index("ix_claim_no_alias_code_norm", "claim_no_alias", ["code_norm"])
    op.create_index(
        "ix_claim_no_alias_division_id", "claim_no_alias", ["division_id"]
    )


def _create_claim_alokasi(inspector) -> None:
    if inspector.has_table("claim_alokasi"):
        return

    op.create_table(
        "claim_alokasi",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("realisasi_baris_id", sa.Uuid(), nullable=False),
        sa.Column("nominal", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("catatan", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["claim_id"], ["claim.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["realisasi_baris_id"], ["realisasi_baris.id"]
        ),
        sa.ForeignKeyConstraint(["created_by"], ["app_user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "claim_id", "realisasi_baris_id", name="uq_claim_alokasi_claim_baris"
        ),
        sa.CheckConstraint("nominal > 0", name="claim_alokasi_nominal_positive"),
    )
    op.create_index("ix_claim_alokasi_claim_id", "claim_alokasi", ["claim_id"])
    op.create_index(
        "ix_claim_alokasi_division_id", "claim_alokasi", ["division_id"]
    )
    op.create_index(
        "ix_claim_alokasi_realisasi_baris_id",
        "claim_alokasi",
        ["realisasi_baris_id"],
    )


def _create_division_setting(inspector) -> None:
    if inspector.has_table("division_setting"):
        return

    op.create_table(
        "division_setting",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["updated_by"], ["app_user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "division_id", "key", name="uq_division_setting_div_key"
        ),
    )
    op.create_index(
        "ix_division_setting_division_id", "division_setting", ["division_id"]
    )


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    _create_realisasi(inspector)
    _create_realisasi_baris(inspector)
    _create_claim(inspector)
    _create_claim_program(inspector)
    _create_claim_baris(inspector)
    _create_claim_no_alias(inspector)
    _create_claim_alokasi(inspector)
    _create_division_setting(inspector)


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    # realisasi and realisasi_baris are created earlier in the chain, so only
    # the tables owned by this migration are dropped here.
    for table in (
        "claim_alokasi",
        "claim_baris",
        "claim_no_alias",
        "claim_program",
        "claim",
        "division_setting",
    ):
        if inspector.has_table(table):
            op.drop_table(table)
