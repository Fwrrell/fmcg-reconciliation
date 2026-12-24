"""add centralized tax tables and snapshot columns

Revision ID: m6f7a8b9c0d1
Revises: l5e6f7a8b9c0
Create Date: 2026-12-24 23:55:00.000000

"""
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa


revision = "m6f7a8b9c0d1"
down_revision = "l5e6f7a8b9c0"
branch_labels = None
depends_on = None


def _table_exists(inspector, name: str) -> bool:
    return name in inspector.get_table_names()


def _column_names(inspector, table_name: str) -> set[str]:
    return {col["name"] for col in inspector.get_columns(table_name)}


def _has_fk(inspector, table_name: str, column_name: str, ref_table: str) -> bool:
    return any(
        fk.get("referred_table") == ref_table
        and fk.get("constrained_columns") == [column_name]
        for fk in inspector.get_foreign_keys(table_name)
    )


def _has_check(inspector, table_name: str, check_name: str) -> bool:
    return any(
        ck.get("name") == check_name
        for ck in inspector.get_check_constraints(table_name)
    )


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    now = datetime.now(timezone.utc)

    # 1. global_setting table
    if not _table_exists(inspector, "global_setting"):
        op.create_table(
            "global_setting",
            sa.Column("key", sa.String(length=100), primary_key=True, nullable=False),
            sa.Column("value", sa.JSON(), nullable=False),
            sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("app_user.id"), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    existing_global = bind.execute(
        sa.text("SELECT key FROM global_setting WHERE key = 'ppn_rate_default'")
    ).first()
    if not existing_global:
        bind.execute(
            sa.text(
                "INSERT INTO global_setting (key, value, updated_by, updated_at) "
                "VALUES ('ppn_rate_default', CAST(:val AS JSON), NULL, :ts)"
            ),
            {"val": "11.0", "ts": now},
        )

    # Clear unedited legacy-seeded division ppn_rate_default rows so divisions inherit global PPN 11%
    bind.execute(
        sa.text(
            "DELETE FROM division_setting "
            "WHERE key = 'ppn_rate_default' AND updated_by IS NULL"
        )
    )

    # 2. pph_rate table + initial seed
    if not _table_exists(inspector, "pph_rate"):
        op.create_table(
            "pph_rate",
            sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
            sa.Column("name", sa.String(length=100), nullable=False, unique=True),
            sa.Column("rate", sa.Numeric(5, 2), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Uuid(), sa.ForeignKey("app_user.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("rate >= 0 AND rate <= 100", name="pph_rate_range_check"),
        )

    seed_rates = [
        ("Tanpa PPh (0%)", "0.00", True, 1),
        ("PPh 23 (2%)", "2.00", False, 2),
        ("PPh 4(2) Sewa (10%)", "10.00", False, 3),
    ]
    for name, rate_str, is_def, order_idx in seed_rates:
        exists = bind.execute(
            sa.text("SELECT id FROM pph_rate WHERE name = :name"),
            {"name": name},
        ).first()
        if not exists:
            bind.execute(
                sa.text(
                    "INSERT INTO pph_rate (id, name, rate, is_active, sort_order, is_default, created_by, created_at, updated_at) "
                    "VALUES (:id, :name, :rate, true, :sort_order, :is_default, NULL, :ts, :ts)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "name": name,
                    "rate": rate_str,
                    "sort_order": order_idx,
                    "is_default": is_def,
                    "ts": now,
                },
            )

    inspector = sa.inspect(bind)

    # 3. promo tax snapshot columns
    promo_cols = _column_names(inspector, "promo")
    if "ppn_type" not in promo_cols:
        op.add_column(
            "promo",
            sa.Column(
                "ppn_type",
                sa.String(length=20),
                nullable=False,
                server_default="PPN_KELUARAN",
            ),
        )
    if "ppn_amount" not in promo_cols:
        op.add_column("promo", sa.Column("ppn_amount", sa.Numeric(18, 2), nullable=True))
    if "pph_rate_id" not in promo_cols:
        op.add_column("promo", sa.Column("pph_rate_id", sa.Uuid(), nullable=True))
    if "pph_rate" not in promo_cols:
        op.add_column(
            "promo",
            sa.Column(
                "pph_rate",
                sa.Numeric(5, 2),
                nullable=False,
                server_default="0.00",
            ),
        )
    if "pph_amount" not in promo_cols:
        op.add_column("promo", sa.Column("pph_amount", sa.Numeric(18, 2), nullable=True))

    inspector = sa.inspect(bind)
    if not _has_fk(inspector, "promo", "pph_rate_id", "pph_rate"):
        op.create_foreign_key(
            "fk_promo_pph_rate_id",
            "promo",
            "pph_rate",
            ["pph_rate_id"],
            ["id"],
        )
    if not _has_check(inspector, "promo", "promo_ppn_type_check"):
        op.create_check_constraint(
            "promo_ppn_type_check",
            "promo",
            "ppn_type IN ('PPN_KELUARAN', 'PPN_MASUKAN', 'PPN_DIRECT')",
        )

    bind.execute(
        sa.text(
            "UPDATE promo SET ppn_type = CASE "
            "WHEN is_ppn_included IS TRUE THEN 'PPN_MASUKAN' "
            "ELSE 'PPN_KELUARAN' END "
            "WHERE ppn_type = 'PPN_KELUARAN' AND is_ppn_included IS TRUE"
        )
    )

    # 4. promo_entri tax snapshot columns
    entri_cols = _column_names(inspector, "promo_entri")
    if "ppn_type" not in entri_cols:
        op.add_column("promo_entri", sa.Column("ppn_type", sa.String(length=20), nullable=True))
    if "ppn_rate" not in entri_cols:
        op.add_column("promo_entri", sa.Column("ppn_rate", sa.Numeric(5, 2), nullable=True))
    if "dpp_amount" not in entri_cols:
        op.add_column("promo_entri", sa.Column("dpp_amount", sa.Numeric(18, 2), nullable=True))
    if "ppn_amount" not in entri_cols:
        op.add_column("promo_entri", sa.Column("ppn_amount", sa.Numeric(18, 2), nullable=True))
    if "pph_rate_id" not in entri_cols:
        op.add_column("promo_entri", sa.Column("pph_rate_id", sa.Uuid(), nullable=True))

    inspector = sa.inspect(bind)
    if not _has_fk(inspector, "promo_entri", "pph_rate_id", "pph_rate"):
        op.create_foreign_key(
            "fk_promo_entri_pph_rate_id",
            "promo_entri",
            "pph_rate",
            ["pph_rate_id"],
            ["id"],
        )
    if not _has_check(inspector, "promo_entri", "entri_ppn_type_check"):
        op.create_check_constraint(
            "entri_ppn_type_check",
            "promo_entri",
            "ppn_type IS NULL OR ppn_type IN ('PPN_KELUARAN', 'PPN_MASUKAN', 'PPN_DIRECT')",
        )

    # Backfill existing promo_entri rows safely
    bind.execute(
        sa.text(
            "UPDATE promo_entri pe "
            "SET ppn_type = COALESCE(pe.ppn_type, CASE WHEN pe.is_ppn_included IS FALSE THEN 'PPN_KELUARAN' ELSE 'PPN_MASUKAN' END), "
            "    ppn_rate = COALESCE(pe.ppn_rate, p.ppn_rate, 11.00), "
            "    dpp_amount = COALESCE(pe.dpp_amount, ROUND(CASE "
            "        WHEN pe.is_ppn_included IS FALSE THEN pe.nominal "
            "        ELSE pe.nominal / (1 + COALESCE(pe.ppn_rate, p.ppn_rate, 11.00) / 100.0) "
            "    END, 2)) "
            "FROM promo p "
            "WHERE pe.promo_id = p.id"
        )
    )

    # 5. claim and claim_program tax columns
    claim_cols = _column_names(inspector, "claim")
    if "ppn_type" not in claim_cols:
        op.add_column("claim", sa.Column("ppn_type", sa.String(length=20), nullable=True))

    inspector = sa.inspect(bind)
    if not _has_check(inspector, "claim", "claim_ppn_type_check"):
        op.create_check_constraint(
            "claim_ppn_type_check",
            "claim",
            "ppn_type IS NULL OR ppn_type IN ('PPN_KELUARAN', 'PPN_MASUKAN', 'PPN_DIRECT', 'MIXED')",
        )

    bind.execute(
        sa.text(
            "UPDATE claim SET ppn_type = CASE "
            "WHEN is_ppn_included IS FALSE THEN 'PPN_KELUARAN' "
            "ELSE 'PPN_MASUKAN' END "
            "WHERE ppn_type IS NULL"
        )
    )

    cp_cols = _column_names(inspector, "claim_program")
    if "ppn_type" not in cp_cols:
        op.add_column("claim_program", sa.Column("ppn_type", sa.String(length=20), nullable=True))
    if "ppn_rate" not in cp_cols:
        op.add_column("claim_program", sa.Column("ppn_rate", sa.Numeric(5, 2), nullable=True))
    if "dpp" not in cp_cols:
        op.add_column("claim_program", sa.Column("dpp", sa.Numeric(18, 2), nullable=True))
    if "ppn_amount" not in cp_cols:
        op.add_column("claim_program", sa.Column("ppn_amount", sa.Numeric(18, 2), nullable=True))
    if "pph_rate_id" not in cp_cols:
        op.add_column("claim_program", sa.Column("pph_rate_id", sa.Uuid(), nullable=True))
    if "pph_rate" not in cp_cols:
        op.add_column("claim_program", sa.Column("pph_rate", sa.Numeric(5, 2), nullable=True))
    if "pph_amount" not in cp_cols:
        op.add_column("claim_program", sa.Column("pph_amount", sa.Numeric(18, 2), nullable=True))

    inspector = sa.inspect(bind)
    if not _has_fk(inspector, "claim_program", "pph_rate_id", "pph_rate"):
        op.create_foreign_key(
            "fk_claim_program_pph_rate_id",
            "claim_program",
            "pph_rate",
            ["pph_rate_id"],
            ["id"],
        )
    if not _has_check(inspector, "claim_program", "claim_program_ppn_type_check"):
        op.create_check_constraint(
            "claim_program_ppn_type_check",
            "claim_program",
            "ppn_type IS NULL OR ppn_type IN ('PPN_KELUARAN', 'PPN_MASUKAN', 'PPN_DIRECT')",
        )

    bind.execute(
        sa.text(
            "UPDATE claim_program cp "
            "SET ppn_type = COALESCE(cp.ppn_type, p.ppn_type, 'PPN_KELUARAN'), "
            "    ppn_rate = COALESCE(cp.ppn_rate, c.ppn_rate, p.ppn_rate, 11.00), "
            "    dpp = COALESCE(cp.dpp, CASE "
            "        WHEN c.total_claim > 0 AND c.dpp IS NOT NULL "
            "        THEN ROUND(cp.nominal * c.dpp / c.total_claim, 2) "
            "        ELSE cp.nominal END) "
            "FROM claim c, promo p "
            "WHERE cp.claim_id = c.id AND cp.promo_id = p.id"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if _has_check(inspector, "claim_program", "claim_program_ppn_type_check"):
        op.drop_constraint("claim_program_ppn_type_check", "claim_program", type_="check")
    if _has_fk(inspector, "claim_program", "pph_rate_id", "pph_rate"):
        op.drop_constraint("fk_claim_program_pph_rate_id", "claim_program", type_="foreignkey")
    cp_cols = _column_names(inspector, "claim_program")
    for col in ("pph_amount", "pph_rate", "pph_rate_id", "ppn_amount", "dpp", "ppn_rate", "ppn_type"):
        if col in cp_cols:
            op.drop_column("claim_program", col)

    if _has_check(inspector, "claim", "claim_ppn_type_check"):
        op.drop_constraint("claim_ppn_type_check", "claim", type_="check")
    if "ppn_type" in _column_names(inspector, "claim"):
        op.drop_column("claim", "ppn_type")

    if _has_check(inspector, "promo_entri", "entri_ppn_type_check"):
        op.drop_constraint("entri_ppn_type_check", "promo_entri", type_="check")
    if _has_fk(inspector, "promo_entri", "pph_rate_id", "pph_rate"):
        op.drop_constraint("fk_promo_entri_pph_rate_id", "promo_entri", type_="foreignkey")
    entri_cols = _column_names(inspector, "promo_entri")
    for col in ("pph_rate_id", "ppn_amount", "dpp_amount", "ppn_rate", "ppn_type"):
        if col in entri_cols:
            op.drop_column("promo_entri", col)

    if _has_check(inspector, "promo", "promo_ppn_type_check"):
        op.drop_constraint("promo_ppn_type_check", "promo", type_="check")
    if _has_fk(inspector, "promo", "pph_rate_id", "pph_rate"):
        op.drop_constraint("fk_promo_pph_rate_id", "promo", type_="foreignkey")
    promo_cols = _column_names(inspector, "promo")
    for col in ("pph_amount", "pph_rate", "pph_rate_id", "ppn_amount", "ppn_type"):
        if col in promo_cols:
            op.drop_column("promo", col)

    inspector = sa.inspect(bind)
    if _table_exists(inspector, "pph_rate"):
        op.drop_table("pph_rate")
    if _table_exists(inspector, "global_setting"):
        op.drop_table("global_setting")
