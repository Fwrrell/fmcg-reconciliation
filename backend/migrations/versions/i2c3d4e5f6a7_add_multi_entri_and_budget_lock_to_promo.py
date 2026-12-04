"""add multi entri and budget lock to promo

Revision ID: i2c3d4e5f6a7
Revises: h1b2c3d4e5f6
Create Date: 2026-12-04 17:40:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


# revision identifiers, used by Alembic.
revision = "i2c3d4e5f6a7"
down_revision = "h1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("promo")}

    if "allow_multi_entri" not in cols:
        op.add_column(
            "promo",
            sa.Column(
                "allow_multi_entri",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
        )
    if "max_entri" not in cols:
        op.add_column(
            "promo",
            sa.Column(
                "max_entri",
                sa.Integer(),
                nullable=True,
                server_default=sa.text("1"),
            ),
        )
    if "is_budget_locked" not in cols:
        op.add_column(
            "promo",
            sa.Column(
                "is_budget_locked",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
        )

    # Backfill existing promos:
    # - Lock budgets that already have an explicit budget_gross > 0
    # - Preserve multi-entry capability for existing promos that already hold >1 active entry
    op.execute(
        sa.text(
            """
            UPDATE promo
            SET is_budget_locked = true
            WHERE budget_gross IS NOT NULL AND budget_gross > 0
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE promo p
            SET allow_multi_entri = true,
                max_entri = NULL
            WHERE (
                SELECT COUNT(*)
                FROM promo_entri e
                WHERE e.promo_id = p.id
                  AND e.status IN ('DRAFT', 'SUBMITTED', 'APPROVED')
            ) > 1
            """
        )
    )


def downgrade():
    bind = op.get_bind()
    inspector = inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("promo")}

    if "is_budget_locked" in cols:
        op.drop_column("promo", "is_budget_locked")
    if "max_entri" in cols:
        op.drop_column("promo", "max_entri")
    if "allow_multi_entri" in cols:
        op.drop_column("promo", "allow_multi_entri")
