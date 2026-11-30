"""add cn_usage, cn_usage_do, cn_usage_link, cn_usage_cn tables

Revision ID: f8a1b2c3d4e5
Revises: e5f7a9b1c3d4
Create Date: 2026-11-30 23:20:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "f8a1b2c3d4e5"
down_revision = "e5f7a9b1c3d4"
branch_labels = None
depends_on = None


def _create_cn_usage(inspector) -> None:
    if inspector.has_table("cn_usage"):
        return

    op.create_table(
        "cn_usage",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("no_usage", sa.String(length=100), nullable=False),
        sa.Column("no_usage_norm", sa.String(length=100), nullable=False),
        sa.Column("tgl_bayar", sa.Date(), nullable=False),
        sa.Column("total", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("sign_convention", sa.String(length=30), nullable=False),
        sa.Column("unit", sa.String(length=50), nullable=True),
        sa.Column("sumber", sa.String(length=20), nullable=False),
        sa.Column("import_batch_id", sa.Uuid(), nullable=True),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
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
        sa.ForeignKeyConstraint(["koreksi_dari_id"], ["cn_usage.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["app_user.id"]),
        sa.ForeignKeyConstraint(["approved_by"], ["app_user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "division_id", "no_usage_norm", name="uq_cn_usage_div_no_norm"
        ),
        sa.UniqueConstraint("import_batch_id", name="uq_cn_usage_import_batch"),
        sa.CheckConstraint(
            "status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED')",
            name="cn_usage_status_check",
        ),
        sa.CheckConstraint(
            "sumber IN ('IMPORT','MANUAL','LEGACY')",
            name="cn_usage_sumber_check",
        ),
        sa.CheckConstraint(
            "sign_convention IN ('POTONGAN_NEGATIF','NILAI_POSITIF')",
            name="cn_usage_sign_check",
        ),
    )
    op.create_index("ix_cn_usage_division_id", "cn_usage", ["division_id"])
    op.create_index("ix_cn_usage_no_usage_norm", "cn_usage", ["no_usage_norm"])
    op.create_index(
        "ix_cn_usage_div_tgl_status",
        "cn_usage",
        ["division_id", "tgl_bayar", "status"],
    )


def _create_cn_usage_do(inspector) -> None:
    if inspector.has_table("cn_usage_do"):
        return

    op.create_table(
        "cn_usage_do",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("cn_usage_id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("no_do", sa.String(length=100), nullable=False),
        sa.Column("no_do_norm", sa.String(length=100), nullable=False),
        sa.Column("jenis_dokumen", sa.String(length=30), nullable=True),
        sa.Column("tgl_dokumen", sa.Date(), nullable=True),
        sa.Column("nilai", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("unit", sa.String(length=50), nullable=True),
        sa.Column("keterangan", sa.Text(), nullable=True),
        sa.Column("import_row_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["cn_usage_id"], ["cn_usage.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["import_row_id"], ["import_row.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("import_row_id"),
        sa.CheckConstraint(
            "jenis_dokumen IN ('DO','KWITANSI','INVOICE','TIDAK_DIKETAHUI')",
            name="cn_usage_do_jenis_check",
        ),
    )
    op.create_index("ix_cn_usage_do_cn_usage_id", "cn_usage_do", ["cn_usage_id"])
    op.create_index("ix_cn_usage_do_division_id", "cn_usage_do", ["division_id"])
    op.create_index(
        "ix_cn_usage_do_div_no_norm", "cn_usage_do", ["division_id", "no_do_norm"]
    )


def _create_cn_usage_link(inspector) -> None:
    if inspector.has_table("cn_usage_link"):
        return

    op.create_table(
        "cn_usage_link",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("cn_usage_do_id", sa.Uuid(), nullable=False),
        sa.Column("credit_note_id", sa.Uuid(), nullable=False),
        sa.Column("nominal", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("match_score", sa.Integer(), nullable=True),
        sa.Column("confirmed_by", sa.Uuid(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(
            ["cn_usage_do_id"], ["cn_usage_do.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["credit_note_id"], ["credit_note.id"]),
        sa.ForeignKeyConstraint(["confirmed_by"], ["app_user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "cn_usage_do_id", "credit_note_id", name="uq_cn_usage_link_do_cn"
        ),
        sa.CheckConstraint(
            "status IN ('SARAN','DIKONFIRMASI')",
            name="cn_usage_link_status_check",
        ),
        sa.CheckConstraint("nominal > 0", name="cn_usage_link_nominal_positive"),
    )
    op.create_index("ix_cn_usage_link_division_id", "cn_usage_link", ["division_id"])
    op.create_index(
        "ix_cn_usage_link_cn_usage_do_id", "cn_usage_link", ["cn_usage_do_id"]
    )
    op.create_index(
        "ix_cn_usage_link_credit_note_id", "cn_usage_link", ["credit_note_id"]
    )
    op.create_index(
        "ix_cn_usage_link_cn_status", "cn_usage_link", ["credit_note_id", "status"]
    )


def _create_cn_usage_cn(inspector) -> None:
    if inspector.has_table("cn_usage_cn"):
        return

    op.create_table(
        "cn_usage_cn",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("cn_usage_id", sa.Uuid(), nullable=False),
        sa.Column("credit_note_id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("nominal", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["cn_usage_id"], ["cn_usage.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["credit_note_id"], ["credit_note.id"]),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "cn_usage_id", "credit_note_id", name="uq_cn_usage_cn_pair"
        ),
        sa.CheckConstraint("nominal > 0", name="cn_usage_cn_nominal_positive"),
    )
    op.create_index("ix_cn_usage_cn_cn_usage_id", "cn_usage_cn", ["cn_usage_id"])
    op.create_index(
        "ix_cn_usage_cn_credit_note_id", "cn_usage_cn", ["credit_note_id"]
    )
    op.create_index("ix_cn_usage_cn_division_id", "cn_usage_cn", ["division_id"])


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    _create_cn_usage(inspector)
    _create_cn_usage_do(inspector)
    _create_cn_usage_link(inspector)
    _create_cn_usage_cn(inspector)


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table in ("cn_usage_cn", "cn_usage_link", "cn_usage_do", "cn_usage"):
        if inspector.has_table(table):
            op.drop_table(table)
