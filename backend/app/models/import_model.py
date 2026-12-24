import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import db


class ImportBatch(db.Model):
    __tablename__ = "import_batch"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id"), nullable=False
    )

    file_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # 'PROMO_FCID', 'PROMO_BP', 'PROMO_VERMIS', 'NOTA_RETUR'
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    status: Mapped[str] = mapped_column(
        String(20), default="STAGED", nullable=False
    )  # 'STAGED', 'VALIDATED', 'POSTED', 'CANCELLED', 'FAILED'

    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    warning_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    summary: Mapped[dict | None] = mapped_column(db.JSON, nullable=True)

    posted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    submitted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id"), nullable=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    rows = relationship(
        "ImportRow", backref="batch", cascade="all, delete-orphan", lazy="dynamic"
    )

    __table_args__ = (
        CheckConstraint(
          "status IN ('STAGED', 'VALIDATED', 'PENDING_APPROVAL', 'POSTED', 'REJECTED', 'CANCELLED', 'FAILED')",
          name="import_batch_status_check",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class ImportRow(db.Model):
    __tablename__ = "import_row"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("import_batch.id", ondelete="CASCADE"), nullable=False, index=True
    )

    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_data: Mapped[dict] = mapped_column(db.JSON, nullable=False)
    parsed_data: Mapped[dict] = mapped_column(db.JSON, nullable=False)

    resolved_promo_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("promo.id"), nullable=True
    )
    resolved_claim_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("claim.id"), nullable=True
    )

    validation_status: Mapped[str] = mapped_column(
        String(20), default="VALID", nullable=False
    )  # 'VALID', 'WARNING', 'ERROR', 'IGNORED'
    validation_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    is_ignored: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        CheckConstraint(
            "validation_status IN ('VALID', 'WARNING', 'ERROR', 'IGNORED')",
            name="import_row_status_check",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
