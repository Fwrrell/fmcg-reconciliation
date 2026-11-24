"""backfill realisasi_programs

Revision ID: b2c4d6e8f0a1
Revises: a7c3e9d1f5b2
Create Date: 2026-11-24 14:00:00.000000

"""
from datetime import datetime, timezone
from decimal import Decimal
import uuid

from alembic import op
import sqlalchemy as sa


revision = "b2c4d6e8f0a1"
down_revision = "a7c3e9d1f5b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    # Check existing realisasi_program rows for idempotency
    existing_programs = bind.execute(
        sa.text("SELECT realisasi_id, promo_id FROM realisasi_program")
    ).fetchall()
    existing_realisasi_ids = {str(row[0]) for row in existing_programs}
    existing_pairs = {(str(row[0]), str(row[1])) for row in existing_programs}

    # Fetch realisasi rows that currently have no program rows
    realisasi_rows = bind.execute(
        sa.text("SELECT id, division_id, promo_id, total_bruto FROM realisasi")
    ).fetchall()
    unbackfilled_realisasi = [
        row for row in realisasi_rows if str(row[0]) not in existing_realisasi_ids
    ]
    if not unbackfilled_realisasi:
        return

    # Check which realisasi have baris
    realisasi_with_baris = {
        str(row[0])
        for row in bind.execute(
            sa.text("SELECT DISTINCT realisasi_id FROM realisasi_baris")
        ).fetchall()
    }

    # Group realisasi_baris by promo_id and sum nilai_realisasi
    baris_rows = bind.execute(
        sa.text(
            "SELECT realisasi_id, promo_id, SUM(nilai_realisasi) "
            "FROM realisasi_baris "
            "WHERE promo_id IS NOT NULL "
            "GROUP BY realisasi_id, promo_id"
        )
    ).fetchall()
    # Map each realisasi_id to a list of (promo_id, sum_val) tuples
    baris_by_realisasi = {}
    for b_row in baris_rows:
        r_id_str = str(b_row[0])
        promo_id = b_row[1]
        sum_val = Decimal(str(b_row[2])) if b_row[2] is not None else Decimal("0")
        baris_by_realisasi.setdefault(r_id_str, []).append((promo_id, sum_val))

    realisasi_program_table = sa.table(
        "realisasi_program",
        sa.column("id", sa.Uuid()),
        sa.column("realisasi_id", sa.Uuid()),
        sa.column("division_id", sa.Uuid()),
        sa.column("promo_id", sa.Uuid()),
        sa.column("nominal", sa.Numeric(18, 2)),
        sa.column("is_primary", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )

    now = datetime.now(timezone.utc)
    # Collect rows to bulk insert
    rows_to_insert = []

    for r_row in unbackfilled_realisasi:
        r_id = r_row[0]
        division_id = r_row[1]
        header_promo_id = r_row[2]
        total_bruto = r_row[3]
        r_id_str = str(r_id)

        if r_id_str in realisasi_with_baris:
            for promo_id, nominal in baris_by_realisasi.get(r_id_str, []):
                if nominal <= Decimal("0"):
                    continue
                pair_key = (r_id_str, str(promo_id))
                if pair_key in existing_pairs:
                    continue
                existing_pairs.add(pair_key)
                is_primary = (str(promo_id) == str(header_promo_id))
                rows_to_insert.append(
                    {
                        "id": uuid.uuid4(),
                        "realisasi_id": r_id,
                        "division_id": division_id,
                        "promo_id": promo_id,
                        "nominal": nominal,
                        "is_primary": is_primary,
                        "created_at": now,
                    }
                )
        else:
            nominal = (
                Decimal(str(total_bruto)) if total_bruto is not None else Decimal("0")
            )
            if nominal <= Decimal("0") or not header_promo_id:
                continue
            pair_key = (r_id_str, str(header_promo_id))
            if pair_key in existing_pairs:
                continue
            existing_pairs.add(pair_key)
            rows_to_insert.append(
                {
                    "id": uuid.uuid4(),
                    "realisasi_id": r_id,
                    "division_id": division_id,
                    "promo_id": header_promo_id,
                    "nominal": nominal,
                    "is_primary": True,
                    "created_at": now,
                }
            )

    if rows_to_insert:
        op.bulk_insert(realisasi_program_table, rows_to_insert)


def downgrade() -> None:
    # No-op: this migration is a data backfill only.
    pass
