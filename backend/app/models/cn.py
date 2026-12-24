import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import db


class CreditNote(db.Model):
    __tablename__ = "credit_note"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )

    no_cn: Mapped[str] = mapped_column(String(100), nullable=False)
    no_cn_norm: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    tgl_cn: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    jenis: Mapped[str] = mapped_column(String(10), nullable=False, default="CN")
    transfer_account: Mapped[str | None] = mapped_column(String(100), nullable=True)

    total_cn: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    is_ppn_included: Mapped[bool | None] = mapped_column(Boolean, default=True)
    ppn_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    dpp: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    ppn_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    pph_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    pph_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    total_net: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    sumber: Mapped[str] = mapped_column(String(20), nullable=False, default="MANUAL")
    status_source: Mapped[str | None] = mapped_column(String(255), nullable=True)

    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batch.id"), nullable=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("document.id"), nullable=True
    )
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    hidden_reason: Mapped[str | None] = mapped_column(String(50), nullable=True)
    koreksi_dari_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("credit_note.id"), nullable=True
    )
    catatan: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id"), nullable=False
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id"), nullable=True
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

    alokasi = relationship(
        "CnAlokasi",
        backref="credit_note",
        cascade="all, delete-orphan",
        lazy="joined",
    )
    aliases = relationship(
        "CnNoAlias",
        backref="credit_note",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    koreksi_dari = relationship(
        "CreditNote",
        remote_side=[id],
        foreign_keys=[koreksi_dari_id],
    )

    __table_args__ = (
        UniqueConstraint("division_id", "no_cn_norm", name="uq_credit_note_div_no_norm"),
        CheckConstraint(
            "status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED')",
            name="credit_note_status_check",
        ),
        CheckConstraint(
            "sumber IN ('IMPORT','MANUAL','LEGACY')",
            name="credit_note_sumber_check",
        ),
        CheckConstraint(
            "jenis IN ('CN','TF')",
            name="credit_note_jenis_check",
        ),
        CheckConstraint(
            "total_cn <> 0",
            name="credit_note_total_nonzero",
        ),
        Index("ix_credit_note_div_tgl_status", "division_id", "tgl_cn", "status"),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class CnAlokasi(db.Model):
    __tablename__ = "cn_alokasi"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    credit_note_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("credit_note.id", ondelete="CASCADE"), nullable=False, index=True
    )
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("claim.id"), nullable=False, index=True
    )

    nominal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    selisih: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    catatan: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    claim = relationship("Claim", foreign_keys=[claim_id])

    __table_args__ = (
        UniqueConstraint("credit_note_id", "claim_id", name="uq_cn_alokasi_cn_claim"),
        # Allow negative nominal on correction CN allocations while forbidding zero.
        CheckConstraint("nominal <> 0", name="cn_alokasi_nominal_nonzero"),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class CnNoAlias(db.Model):
    __tablename__ = "cn_no_alias"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    credit_note_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("credit_note.id", ondelete="CASCADE"), nullable=False, index=True
    )
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )

    source: Mapped[str] = mapped_column(String(50), nullable=False)
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    code_norm: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        UniqueConstraint(
            "division_id", "source", "code_norm", name="uq_cn_alias_div_source_code"
        ),
        CheckConstraint(
            "source IN ('PRINCIPAL_DMS','GL_BR4','LEGACY_LEDGER','MANUAL')",
            name="cn_alias_source_check",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
