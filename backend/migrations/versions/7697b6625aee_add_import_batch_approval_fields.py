"""add import batch approval fields

Revision ID: 7697b6625aee
Revises: j3d4e5f6a7b8
Create Date: 2026-12-17 23:24:50.390844

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '7697b6625aee'
down_revision = 'j3d4e5f6a7b8'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("import_batch", schema=None) as batch_op:
        batch_op.add_column(sa.Column("submitted_by", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("approved_by", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("reject_reason", sa.Text(), nullable=True))
        batch_op.create_foreign_key("fk_import_batch_submitted_by", "app_user", ["submitted_by"], ["id"])
        batch_op.create_foreign_key("fk_import_batch_approved_by", "app_user", ["approved_by"], ["id"])
        batch_op.drop_constraint("import_batch_status_check", type_="check")
        batch_op.create_check_constraint(
            "import_batch_status_check",
            "status IN ('STAGED', 'VALIDATED', 'PENDING_APPROVAL', 'POSTED', 'REJECTED', 'CANCELLED', 'FAILED')",
        )


def downgrade():
    with op.batch_alter_table("import_batch", schema=None) as batch_op:
        batch_op.drop_constraint("import_batch_status_check", type_="check")
        batch_op.create_check_constraint(
            "import_batch_status_check",
            "status IN ('STAGED', 'VALIDATED', 'POSTED', 'CANCELLED', 'FAILED')",
        )
        batch_op.drop_constraint("fk_import_batch_approved_by", type_="foreignkey")
        batch_op.drop_constraint("fk_import_batch_submitted_by", type_="foreignkey")
        batch_op.drop_column("reject_reason")
        batch_op.drop_column("approved_at")
        batch_op.drop_column("approved_by")
        batch_op.drop_column("submitted_at")
        batch_op.drop_column("submitted_by")