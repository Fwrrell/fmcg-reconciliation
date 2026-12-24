"""add dcv payment import columns

Revision ID: l5e6f7a8b9c0
Revises: k4d5e6f7a8b9
Create Date: 2026-12-24 07:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "l5e6f7a8b9c0"
down_revision = "k4d5e6f7a8b9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    cn_cols = {col["name"] for col in inspector.get_columns("credit_note")}
    if "transfer_account" not in cn_cols:
        op.add_column(
            "credit_note",
            sa.Column("transfer_account", sa.String(length=100), nullable=True),
        )

    import_row_cols = {col["name"] for col in inspector.get_columns("import_row")}
    if "resolved_claim_id" not in import_row_cols:
        op.add_column(
            "import_row",
            sa.Column("resolved_claim_id", sa.Uuid(), nullable=True),
        )

    fks = inspector.get_foreign_keys("import_row")
    has_claim_fk = any(
        fk.get("referred_table") == "claim"
        and fk.get("constrained_columns") == ["resolved_claim_id"]
        for fk in fks
    )
    if not has_claim_fk:
        op.create_foreign_key(
            "fk_import_row_resolved_claim_id",
            "import_row",
            "claim",
            ["resolved_claim_id"],
            ["id"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    fks = inspector.get_foreign_keys("import_row")
    for fk in fks:
        if (
            fk.get("referred_table") == "claim"
            and fk.get("constrained_columns") == ["resolved_claim_id"]
            and fk.get("name")
        ):
            op.drop_constraint(fk["name"], "import_row", type_="foreignkey")

    import_row_cols = {col["name"] for col in inspector.get_columns("import_row")}
    if "resolved_claim_id" in import_row_cols:
        op.drop_column("import_row", "resolved_claim_id")

    cn_cols = {col["name"] for col in inspector.get_columns("credit_note")}
    if "transfer_account" in cn_cols:
        op.drop_column("credit_note", "transfer_account")
