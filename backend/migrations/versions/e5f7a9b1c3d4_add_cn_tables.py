"""add credit_note, cn_alokasi, cn_no_alias tables

Revision ID: e5f7a9b1c3d4
Revises: d4e6f8a0b1c2
Create Date: 2026-11-30 23:05:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "e5f7a9b1c3d4"
down_revision = "d4e6f8a0b1c2"
branch_labels = None
depends_on = None


def _create_credit_note(inspector) -> None:
    if inspector.has_table("credit_note"):
        return

    op.create_table(
        "credit_note",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("no_cn", sa.String(length=100), nullable=False),
        sa.Column("no_cn_norm", sa.String(length=100), nullable=False),
        sa.Column("tgl_cn", sa.Date(), nullable=False),
        sa.Column("jenis", sa.String(length=10), nullable=False),
        sa.Column("total_cn", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("is_ppn_included", sa.Boolean(), nullable=True),
        sa.Column("ppn_rate", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("dpp", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("ppn_amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("pph_rate", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("pph_amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("total_net", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("sumber", sa.String(length=20), nullable=False),
        sa.Column("status_source", sa.String(length=255), nullable=True),
        sa.Column("import_batch_id", sa.Uuid(), nullable=True),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("is_locked", sa.Boolean(), nullable=False),
        sa.Column("koreksi_dari_id", sa.Uuid(), nullable=True),
        sa.Column("catatan", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("reject_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["import_batch_id"], ["import_batch.id"]),
        sa.ForeignKeyConstraint(["document_id"], ["document.id"]),
        sa.ForeignKeyConstraint(["koreksi_dari_id"], ["credit_note.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["app_user.id"]),
        sa.ForeignKeyConstraint(["approved_by"], ["app_user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "division_id", "no_cn_norm", name="uq_credit_note_div_no_norm"
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED')",
            name="credit_note_status_check",
        ),
        sa.CheckConstraint(
            "sumber IN ('IMPORT','MANUAL','LEGACY')",
            name="credit_note_sumber_check",
        ),
        sa.CheckConstraint(
            "jenis IN ('CN','TF')",
            name="credit_note_jenis_check",
        ),
        sa.CheckConstraint(
            "total_cn <> 0",
            name="credit_note_total_nonzero",
        ),
    )
    op.create_index("ix_credit_note_division_id", "credit_note", ["division_id"])
    op.create_index("ix_credit_note_no_cn_norm", "credit_note", ["no_cn_norm"])
    op.create_index(
        "ix_credit_note_div_tgl_status",
        "credit_note",
        ["division_id", "tgl_cn", "status"],
    )


def _create_cn_alokasi(inspector) -> None:
    if inspector.has_table("cn_alokasi"):
        return

    op.create_table(
        "cn_alokasi",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("credit_note_id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("nominal", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("selisih", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("catatan", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["credit_note_id"], ["credit_note.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["claim_id"], ["claim.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "credit_note_id", "claim_id", name="uq_cn_alokasi_cn_claim"
        ),
        sa.CheckConstraint("nominal <> 0", name="cn_alokasi_nominal_nonzero"),
    )
    op.create_index("ix_cn_alokasi_credit_note_id", "cn_alokasi", ["credit_note_id"])
    op.create_index("ix_cn_alokasi_division_id", "cn_alokasi", ["division_id"])
    op.create_index("ix_cn_alokasi_claim_id", "cn_alokasi", ["claim_id"])


def _create_cn_no_alias(inspector) -> None:
    if inspector.has_table("cn_no_alias"):
        return

    op.create_table(
        "cn_no_alias",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("credit_note_id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(length=50), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("code_norm", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["credit_note_id"], ["credit_note.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "division_id", "source", "code_norm", name="uq_cn_alias_div_source_code"
        ),
        sa.CheckConstraint(
            "source IN ('PRINCIPAL_DMS','GL_BR4','LEGACY_LEDGER','MANUAL')",
            name="cn_alias_source_check",
        ),
    )
    op.create_index("ix_cn_no_alias_credit_note_id", "cn_no_alias", ["credit_note_id"])
    op.create_index("ix_cn_no_alias_division_id", "cn_no_alias", ["division_id"])
    op.create_index("ix_cn_no_alias_code_norm", "cn_no_alias", ["code_norm"])


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    _create_credit_note(inspector)
    _create_cn_alokasi(inspector)
    _create_cn_no_alias(inspector)


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table in ("cn_no_alias", "cn_alokasi", "credit_note"):
        if inspector.has_table(table):
            op.drop_table(table)
