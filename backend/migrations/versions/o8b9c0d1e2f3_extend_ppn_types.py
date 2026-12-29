"""extend ppn_type column width and check constraints for TANPA_PPN and PPN_MASUKAN_SELL_OUT_FFI

Revision ID: o8b9c0d1e2f3
Revises: n7a8b9c0d1e2
Create Date: 2026-12-29 15:05:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "o8b9c0d1e2f3"
down_revision = "n7a8b9c0d1e2"
branch_labels = None
depends_on = None

_NEW_VALUES = (
    "'PPN_KELUARAN', 'PPN_MASUKAN', 'PPN_DIRECT', "
    "'TANPA_PPN', 'PPN_MASUKAN_SELL_OUT_FFI'"
)
_OLD_VALUES = "'PPN_KELUARAN', 'PPN_MASUKAN', 'PPN_DIRECT'"


def _column_length(inspector, table_name: str, column_name: str) -> int | None:
    for col in inspector.get_columns(table_name):
        if col["name"] == column_name:
            return getattr(col.get("type"), "length", None)
    return None


def _has_check(inspector, table_name: str, check_name: str) -> bool:
    return any(
        ck.get("name") == check_name
        for ck in inspector.get_check_constraints(table_name)
    )


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    specs = [
        ("promo", False, "PPN_KELUARAN", "promo_ppn_type_check", f"ppn_type IN ({_NEW_VALUES})"),
        (
            "promo_entri",
            True,
            None,
            "entri_ppn_type_check",
            f"ppn_type IS NULL OR ppn_type IN ({_NEW_VALUES})",
        ),
        (
            "claim",
            True,
            None,
            "claim_ppn_type_check",
            f"ppn_type IS NULL OR ppn_type IN ({_NEW_VALUES}, 'MIXED')",
        ),
        (
            "claim_program",
            True,
            None,
            "claim_program_ppn_type_check",
            f"ppn_type IS NULL OR ppn_type IN ({_NEW_VALUES})",
        ),
    ]

    for table_name, nullable, server_def, check_name, check_sql in specs:
        cur_len = _column_length(inspector, table_name, "ppn_type")
        if cur_len is not None and cur_len < 40:
            op.alter_column(
                table_name,
                "ppn_type",
                existing_type=sa.String(length=cur_len),
                type_=sa.String(length=40),
                existing_nullable=nullable,
                existing_server_default=server_def,
            )
        if _has_check(inspector, table_name, check_name):
            op.drop_constraint(check_name, table_name, type_="check")
        op.create_check_constraint(check_name, table_name, check_sql)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    specs = [
        ("claim_program", "claim_program_ppn_type_check", f"ppn_type IS NULL OR ppn_type IN ({_OLD_VALUES})"),
        ("claim", "claim_ppn_type_check", f"ppn_type IS NULL OR ppn_type IN ({_OLD_VALUES}, 'MIXED')"),
        ("promo_entri", "entri_ppn_type_check", f"ppn_type IS NULL OR ppn_type IN ({_OLD_VALUES})"),
        ("promo", "promo_ppn_type_check", f"ppn_type IN ({_OLD_VALUES})"),
    ]

    for table_name, check_name, check_sql in specs:
        if _has_check(inspector, table_name, check_name):
            op.drop_constraint(check_name, table_name, type_="check")
        op.create_check_constraint(check_name, table_name, check_sql)
