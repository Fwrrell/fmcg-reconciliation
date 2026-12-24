"""add realisasi_nd table for multi ND support

Revision ID: k4d5e6f7a8b9
Revises: 7697b6625aee
Create Date: 2026-12-18 12:00:00.000000

"""
from datetime import datetime, timezone
import uuid

from alembic import op
import sqlalchemy as sa


revision = "k4d5e6f7a8b9"
down_revision = "7697b6625aee"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "realisasi_nd" not in inspector.get_table_names():
        op.create_table(
            "realisasi_nd",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("realisasi_id", sa.Uuid(), nullable=False),
            sa.Column("division_id", sa.Uuid(), nullable=False),
            sa.Column("no_nd", sa.String(length=100), nullable=False),
            sa.Column("nilai_pembanding", sa.Numeric(precision=18, scale=2), nullable=True),
            sa.Column("catatan", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "nilai_pembanding IS NULL OR nilai_pembanding >= 0",
                name="realisasi_nd_nilai_pembanding_check",
            ),
            sa.ForeignKeyConstraint(["division_id"], ["division.id"]),
            sa.ForeignKeyConstraint(["realisasi_id"], ["realisasi.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_realisasi_nd_realisasi_id", "realisasi_nd", ["realisasi_id"])
        op.create_index("ix_realisasi_nd_division_id", "realisasi_nd", ["division_id"])
        op.create_index("ix_realisasi_nd_no_nd", "realisasi_nd", ["no_nd"])

    existing_nd = {
        (row.realisasi_id, (row.no_nd or "").strip().casefold())
        for row in bind.execute(
            sa.text("SELECT realisasi_id, no_nd FROM realisasi_nd")
        ).fetchall()
    }
    rows = bind.execute(
        sa.text(
            "SELECT id, division_id, no_nd, total_pembanding "
            "FROM realisasi "
            "WHERE no_nd IS NOT NULL AND btrim(no_nd) <> ''"
        )
    ).fetchall()

    now = datetime.now(timezone.utc)
    nd_table = sa.table(
        "realisasi_nd",
        sa.column("id", sa.Uuid()),
        sa.column("realisasi_id", sa.Uuid()),
        sa.column("division_id", sa.Uuid()),
        sa.column("no_nd", sa.String()),
        sa.column("nilai_pembanding", sa.Numeric(18, 2)),
        sa.column("catatan", sa.Text()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    inserts = []
    for row in rows:
        cleaned_no_nd = row.no_nd.strip()
        key = (row.id, cleaned_no_nd.casefold())
        if key in existing_nd:
            continue
        inserts.append(
            {
                "id": uuid.uuid4(),
                "realisasi_id": row.id,
                "division_id": row.division_id,
                "no_nd": cleaned_no_nd,
                "nilai_pembanding": row.total_pembanding,
                "catatan": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        existing_nd.add(key)

    if inserts:
        bind.execute(nd_table.insert(), inserts)


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "realisasi_nd" not in inspector.get_table_names():
        return
    indexes = {idx["name"] for idx in inspector.get_indexes("realisasi_nd")}
    for index_name in (
        "ix_realisasi_nd_no_nd",
        "ix_realisasi_nd_division_id",
        "ix_realisasi_nd_realisasi_id",
    ):
        if index_name in indexes:
            op.drop_index(index_name, table_name="realisasi_nd")
    op.drop_table("realisasi_nd")
