"""Fix source constraint on promo tables

Revision ID: affc1dd8e291
Revises: 4e6f2ddeac68
Create Date: 2026-11-12 22:39:45.274941

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'affc1dd8e291'
down_revision = '4e6f2ddeac68'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('promo_code_alias', schema=None) as batch_op:
        batch_op.alter_column('source',
               existing_type=sa.VARCHAR(length=20),
               type_=sa.String(length=50),
               existing_nullable=False)

    op.execute(
        "ALTER TABLE promo_code_alias "
        "DROP CONSTRAINT IF EXISTS promo_code_alias_source_check"
    )

    op.add_column(
        'promo_entri',
        sa.Column(
            'source',
            sa.String(length=50),
            nullable=False,
            server_default='MANUAL',
        ),
    )
    op.alter_column('promo_entri', 'source', server_default=None)
    op.create_check_constraint(
        'entri_source_check',
        'promo_entri',
        "source IN ('SCAN', 'BULK_SCAN', 'MANUAL', 'IMPORT')",
    )


def downgrade():
    op.drop_constraint('entri_source_check', 'promo_entri', type_='check')
    op.drop_column('promo_entri', 'source')

    op.create_check_constraint(
        'promo_code_alias_source_check',
        'promo_code_alias',
        "source IN ('SCAN', 'BULK_SCAN', 'MANUAL', 'IMPORT')",
    )

    with op.batch_alter_table('promo_code_alias', schema=None) as batch_op:
        batch_op.alter_column('source',
               existing_type=sa.String(length=50),
               type_=sa.VARCHAR(length=20),
               existing_nullable=False)
