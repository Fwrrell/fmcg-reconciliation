"""add import_batch, import_row and promo.budget_soft

Revision ID: f2a3b4c5d6e7
Revises: e1f8a2b3c4d5
Create Date: 2026-11-19 01:50:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "f2a3b4c5d6e7"
down_revision = "e1f8a2b3c4d5"
branch_labels = None
depends_on = None


def upgrade():
    # 1. Add budget_soft column to promo table
    with op.batch_alter_table("promo", schema=None) as batch_op:
        batch_op.add_column(sa.Column("budget_soft", sa.Numeric(precision=18, scale=2), nullable=True))

    # 2. Create import_batch table
    op.create_table(
        "import_batch",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("division_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("file_type", sa.String(length=50), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="STAGED"),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valid_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("warning_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["app_user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('STAGED', 'VALIDATED', 'POSTED', 'CANCELLED', 'FAILED')",
            name="import_batch_status_check",
        ),
    )
    with op.batch_alter_table("import_batch", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_import_batch_file_hash"), ["file_hash"], unique=False)
        batch_op.create_index(batch_op.f("ix_import_batch_division_id"), ["division_id"], unique=False)

    # 3. Create import_row table
    op.create_table(
        "import_row",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("row_index", sa.Integer(), nullable=False),
        sa.Column("raw_data", sa.JSON(), nullable=False),
        sa.Column("parsed_data", sa.JSON(), nullable=False),
        sa.Column("resolved_promo_id", sa.Uuid(), nullable=True),
        sa.Column("validation_status", sa.String(length=20), nullable=False, server_default="VALID"),
        sa.Column("validation_message", sa.Text(), nullable=True),
        sa.Column("is_ignored", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batch.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["resolved_promo_id"], ["promo.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "validation_status IN ('VALID', 'WARNING', 'ERROR', 'IGNORED')",
            name="import_row_status_check",
        ),
    )
    with op.batch_alter_table("import_row", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_import_row_batch_id"), ["batch_id"], unique=False)


def downgrade():
    op.drop_table("import_row")
    op.drop_table("import_batch")
    with op.batch_alter_table("promo", schema=None) as batch_op:
        batch_op.drop_column("budget_soft")
