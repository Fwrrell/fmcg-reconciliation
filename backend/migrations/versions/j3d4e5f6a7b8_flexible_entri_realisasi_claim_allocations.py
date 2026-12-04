"""flexible entri realisasi and claim allocations

Revision ID: j3d4e5f6a7b8
Revises: i2c3d4e5f6a7
Create Date: 2026-12-04 23:20:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


# revision identifiers, used by Alembic.
revision = "j3d4e5f6a7b8"
down_revision = "i2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = inspect(bind)

    # 1. Drop uniqueness on realisasi_baris.promo_entri_id so one PromoEntri
    #    can be split across multiple Realisasi rows, keeping a non-unique index.
    rb_uqs = inspector.get_unique_constraints("realisasi_baris")
    for uq in rb_uqs:
        if uq.get("column_names") == ["promo_entri_id"] and uq.get("name"):
            op.drop_constraint(uq["name"], "realisasi_baris", type_="unique")

    rb_indexes = inspector.get_indexes("realisasi_baris")
    has_non_unique_entri_idx = False
    for idx in rb_indexes:
        if idx.get("column_names") == ["promo_entri_id"] and idx.get("name"):
            if idx.get("unique"):
                op.drop_index(idx["name"], table_name="realisasi_baris")
            else:
                has_non_unique_entri_idx = True

    if not has_non_unique_entri_idx:
        op.create_index(
            "ix_realisasi_baris_promo_entri_id",
            "realisasi_baris",
            ["promo_entri_id"],
            unique=False,
        )

    # 2. Allow ClaimAlokasi to target either RealisasiBaris OR directly PromoEntri.
    ca_cols = {c["name"]: c for c in inspector.get_columns("claim_alokasi")}
    if "realisasi_baris_id" in ca_cols and not ca_cols["realisasi_baris_id"].get("nullable", True):
        op.alter_column(
            "claim_alokasi",
            "realisasi_baris_id",
            existing_type=sa.Uuid(),
            nullable=True,
        )

    if "promo_entri_id" not in ca_cols:
        op.add_column(
            "claim_alokasi",
            sa.Column("promo_entri_id", sa.Uuid(), nullable=True),
        )
        op.create_foreign_key(
            "fk_claim_alokasi_promo_entri",
            "claim_alokasi",
            "promo_entri",
            ["promo_entri_id"],
            ["id"],
        )

    ca_indexes = {idx["name"] for idx in inspector.get_indexes("claim_alokasi")}
    if "ix_claim_alokasi_promo_entri_id" not in ca_indexes:
        op.create_index(
            "ix_claim_alokasi_promo_entri_id",
            "claim_alokasi",
            ["promo_entri_id"],
            unique=False,
        )

    ca_uqs = {uq["name"] for uq in inspector.get_unique_constraints("claim_alokasi")}
    if "uq_claim_alokasi_claim_entri" not in ca_uqs:
        op.create_unique_constraint(
            "uq_claim_alokasi_claim_entri",
            "claim_alokasi",
            ["claim_id", "promo_entri_id"],
        )

    ca_checks = {ck["name"] for ck in inspector.get_check_constraints("claim_alokasi")}
    if "ck_claim_alokasi_target" not in ca_checks:
        op.create_check_constraint(
            "ck_claim_alokasi_target",
            "claim_alokasi",
            "(realisasi_baris_id IS NOT NULL) OR (promo_entri_id IS NOT NULL)",
        )


def downgrade():
    bind = op.get_bind()
    inspector = inspect(bind)

    ca_checks = {ck["name"] for ck in inspector.get_check_constraints("claim_alokasi")}
    if "ck_claim_alokasi_target" in ca_checks:
        op.drop_constraint("ck_claim_alokasi_target", "claim_alokasi", type_="check")

    ca_uqs = {uq["name"] for uq in inspector.get_unique_constraints("claim_alokasi")}
    if "uq_claim_alokasi_claim_entri" in ca_uqs:
        op.drop_constraint("uq_claim_alokasi_claim_entri", "claim_alokasi", type_="unique")

    ca_indexes = {idx["name"] for idx in inspector.get_indexes("claim_alokasi")}
    if "ix_claim_alokasi_promo_entri_id" in ca_indexes:
        op.drop_index("ix_claim_alokasi_promo_entri_id", table_name="claim_alokasi")

    ca_fks = {fk["name"] for fk in inspector.get_foreign_keys("claim_alokasi")}
    if "fk_claim_alokasi_promo_entri" in ca_fks:
        op.drop_constraint("fk_claim_alokasi_promo_entri", "claim_alokasi", type_="foreignkey")

    ca_cols = {c["name"] for c in inspector.get_columns("claim_alokasi")}
    if "promo_entri_id" in ca_cols:
        op.drop_column("claim_alokasi", "promo_entri_id")
