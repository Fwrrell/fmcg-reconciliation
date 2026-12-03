"""add is_hidden and hidden_reason visibility flags for exhausted budgets

Revision ID: h1b2c3d4e5f6
Revises: g1a2b3c4d5e6
Create Date: 2026-12-04 02:26:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "h1b2c3d4e5f6"
down_revision = "g1a2b3c4d5e6"
branch_labels = None
depends_on = None

TARGET_TABLES = ("promo", "promo_entri", "realisasi", "claim", "credit_note")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    for table in TARGET_TABLES:
        cols = {col["name"] for col in inspector.get_columns(table)}
        indexes = {idx["name"] for idx in inspector.get_indexes(table)}

        if "is_hidden" not in cols:
            op.add_column(
                table,
                sa.Column(
                    "is_hidden",
                    sa.Boolean(),
                    server_default=sa.false(),
                    nullable=False,
                ),
            )
        if "hidden_reason" not in cols:
            op.add_column(
                table,
                sa.Column("hidden_reason", sa.String(length=50), nullable=True),
            )
        idx_name = f"ix_{table}_is_hidden"
        if idx_name not in indexes:
            op.create_index(idx_name, table, ["is_hidden"])

    # Backfill rolled-up promo_entri rows so already-realized receipts become hidden.
    bind.execute(
        sa.text(
            """
            UPDATE promo_entri
            SET is_hidden = TRUE, hidden_reason = 'SUDAH_REALISASI'
            WHERE id IN (
                SELECT rb.promo_entri_id
                FROM realisasi_baris rb
                JOIN realisasi r ON rb.realisasi_id = r.id
                WHERE rb.promo_entri_id IS NOT NULL
                  AND r.status IN ('DRAFT', 'SUBMITTED', 'APPROVED')
            )
            """
        )
    )

    # Backfill realisasi rows whose entire bruto value is claimed by active claims.
    bind.execute(
        sa.text(
            """
            UPDATE realisasi
            SET is_hidden = TRUE, hidden_reason = 'BUDGET_HABIS'
            WHERE total_bruto > 0
              AND total_bruto - COALESCE((
                  SELECT SUM(ca.nominal)
                  FROM claim_alokasi ca
                  JOIN realisasi_baris rb ON ca.realisasi_baris_id = rb.id
                  JOIN claim c ON ca.claim_id = c.id
                  WHERE rb.realisasi_id = realisasi.id
                    AND c.status IN ('DRAFT', 'SUBMITTED', 'APPROVED')
              ), 0) <= 0.01
            """
        )
    )

    # Backfill claim rows whose ceiling is fully covered by active CN allocations.
    bind.execute(
        sa.text(
            """
            UPDATE claim
            SET is_hidden = TRUE, hidden_reason = 'BUDGET_HABIS'
            WHERE total_claim > 0
              AND (
                  CASE
                      WHEN principal_status = 'DISETUJUI' AND amount_approved IS NOT NULL
                      THEN amount_approved
                      ELSE total_claim
                  END
              ) - COALESCE((
                  SELECT SUM(cna.nominal)
                  FROM cn_alokasi cna
                  JOIN credit_note cn ON cna.credit_note_id = cn.id
                  WHERE cna.claim_id = claim.id
                    AND cn.status IN ('DRAFT', 'SUBMITTED', 'APPROVED')
              ), 0) <= 0.01
            """
        )
    )

    # Backfill credit_note rows whose balance is fully used by active CN usages.
    bind.execute(
        sa.text(
            """
            UPDATE credit_note
            SET is_hidden = TRUE, hidden_reason = 'BUDGET_HABIS'
            WHERE total_cn > 0
              AND koreksi_dari_id IS NULL
              AND total_cn - COALESCE((
                  SELECT SUM(
                      CASE
                          WHEN cu.koreksi_dari_id IS NULL THEN cuc.nominal
                          ELSE -cuc.nominal
                      END
                  )
                  FROM cn_usage_cn cuc
                  JOIN cn_usage cu ON cuc.cn_usage_id = cu.id
                  WHERE cuc.credit_note_id = credit_note.id
                    AND cu.status IN ('DRAFT', 'SUBMITTED', 'APPROVED')
              ), 0) <= 1.00
            """
        )
    )

    # Backfill promo rows where both realisasi quota and claim quota are exhausted.
    bind.execute(
        sa.text(
            """
            UPDATE promo
            SET is_hidden = TRUE, hidden_reason = 'BUDGET_HABIS'
            WHERE budget_gross IS NOT NULL
              AND budget_gross > 0
              AND budget_gross - (
                  COALESCE((
                      SELECT SUM(rp.nominal)
                      FROM realisasi_program rp
                      JOIN realisasi r ON rp.realisasi_id = r.id
                      WHERE rp.promo_id = promo.id
                        AND r.status IN ('DRAFT', 'SUBMITTED', 'APPROVED')
                  ), 0)
                  + COALESCE((
                      SELECT SUM(pe.nominal)
                      FROM promo_entri pe
                      WHERE pe.promo_id = promo.id
                        AND pe.status IN ('DRAFT', 'SUBMITTED', 'APPROVED')
                        AND pe.id NOT IN (
                            SELECT rb.promo_entri_id
                            FROM realisasi_baris rb
                            JOIN realisasi r2 ON rb.realisasi_id = r2.id
                            WHERE rb.promo_entri_id IS NOT NULL
                              AND r2.status IN ('DRAFT', 'SUBMITTED', 'APPROVED')
                        )
                  ), 0)
              ) <= 0.01
              AND budget_gross - COALESCE((
                  SELECT SUM(cp.nominal)
                  FROM claim_program cp
                  JOIN claim c ON cp.claim_id = c.id
                  WHERE cp.promo_id = promo.id
                    AND c.status IN ('DRAFT', 'SUBMITTED', 'APPROVED')
              ), 0) <= 0.01
            """
        )
    )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    for table in reversed(TARGET_TABLES):
        cols = {col["name"] for col in inspector.get_columns(table)}
        indexes = {idx["name"] for idx in inspector.get_indexes(table)}
        idx_name = f"ix_{table}_is_hidden"
        if idx_name in indexes:
            op.drop_index(idx_name, table_name=table)
        if "hidden_reason" in cols:
            op.drop_column(table, "hidden_reason")
        if "is_hidden" in cols:
            op.drop_column(table, "is_hidden")
