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


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    # 1. Add budget_soft column to promo table if not exists
    existing_promo_cols = {col["name"] for col in inspector.get_columns("promo")}
    if "budget_soft" not in existing_promo_cols:
        op.add_column(
            "promo",
            sa.Column("budget_soft", sa.Numeric(precision=18, scale=2), nullable=True),
        )

    tables = set(inspector.get_table_names())

    # 2. Create import_batch table if not exists
    if "import_batch" not in tables:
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
        op.create_index("ix_import_batch_file_hash", "import_batch", ["file_hash"])
        op.create_index("ix_import_batch_division_id", "import_batch", ["division_id"])

    # 3. Create import_row table if not exists
    if "import_row" not in tables:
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
        op.create_index("ix_import_row_batch_id", "import_row", ["batch_id"])


def downgrade() -> None:
    op.drop_table("import_row")
    op.drop_table("import_batch")
    op.drop_column("promo", "budget_soft")
