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
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import db


class CnUsage(db.Model):
    __tablename__ = "cn_usage"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )

    no_usage: Mapped[str] = mapped_column(String(100), nullable=False)
    no_usage_norm: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    tgl_bayar: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    sign_convention: Mapped[str] = mapped_column(
        String(30), nullable=False, default="POTONGAN_NEGATIF"
    )
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sumber: Mapped[str] = mapped_column(String(20), nullable=False, default="MANUAL")

    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batch.id"), nullable=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("document.id"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    koreksi_dari_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("cn_usage.id"), nullable=True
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

    baris = relationship(
        "CnUsageDo",
        backref="cn_usage",
        cascade="all, delete-orphan",
        order_by="CnUsageDo.created_at",
        lazy="selectin",
    )
    links = relationship(
        "CnUsageLink",
        secondary="cn_usage_do",
        primaryjoin="CnUsage.id == CnUsageDo.cn_usage_id",
        secondaryjoin="CnUsageDo.id == CnUsageLink.cn_usage_do_id",
        viewonly=True,
        lazy="selectin",
    )
    pemakaian_cn = relationship(
        "CnUsageCn",
        backref="cn_usage",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    koreksi_dari = relationship(
        "CnUsage",
        remote_side=[id],
        foreign_keys=[koreksi_dari_id],
    )

    __table_args__ = (
        UniqueConstraint("division_id", "no_usage_norm", name="uq_cn_usage_div_no_norm"),
        UniqueConstraint("import_batch_id", name="uq_cn_usage_import_batch"),
        CheckConstraint(
            "status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED')",
            name="cn_usage_status_check",
        ),
        CheckConstraint(
            "sumber IN ('IMPORT','MANUAL','LEGACY')",
            name="cn_usage_sumber_check",
        ),
        CheckConstraint(
            "sign_convention IN ('POTONGAN_NEGATIF','NILAI_POSITIF')",
            name="cn_usage_sign_check",
        ),
        Index("ix_cn_usage_div_tgl_status", "division_id", "tgl_bayar", "status"),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class CnUsageDo(db.Model):
    __tablename__ = "cn_usage_do"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    cn_usage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cn_usage.id", ondelete="CASCADE"), nullable=False, index=True
    )
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )

    no_do: Mapped[str] = mapped_column(String(100), nullable=False)
    no_do_norm: Mapped[str] = mapped_column(String(100), nullable=False)
    jenis_dokumen: Mapped[str | None] = mapped_column(String(30), nullable=True)
    tgl_dokumen: Mapped[date | None] = mapped_column(Date, nullable=True)
    nilai: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    keterangan: Mapped[str | None] = mapped_column(Text, nullable=True)

    import_row_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_row.id"), nullable=True, unique=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    links = relationship(
        "CnUsageLink",
        backref="usage_do",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        CheckConstraint(
            "jenis_dokumen IN ('DO','KWITANSI','INVOICE','TIDAK_DIKETAHUI')",
            name="cn_usage_do_jenis_check",
        ),
        Index("ix_cn_usage_do_div_no_norm", "division_id", "no_do_norm"),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class CnUsageLink(db.Model):
    __tablename__ = "cn_usage_link"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )
    cn_usage_do_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cn_usage_do.id", ondelete="CASCADE"), nullable=False, index=True
    )
    credit_note_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("credit_note.id"), nullable=False, index=True
    )

    nominal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="SARAN")
    match_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id"), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    credit_note = relationship("CreditNote", foreign_keys=[credit_note_id])

    __table_args__ = (
        UniqueConstraint(
            "cn_usage_do_id", "credit_note_id", name="uq_cn_usage_link_do_cn"
        ),
        CheckConstraint(
            "status IN ('SARAN','DIKONFIRMASI')",
            name="cn_usage_link_status_check",
        ),
        CheckConstraint("nominal > 0", name="cn_usage_link_nominal_positive"),
        Index("ix_cn_usage_link_cn_status", "credit_note_id", "status"),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class CnUsageCn(db.Model):
    __tablename__ = "cn_usage_cn"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    cn_usage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cn_usage.id", ondelete="CASCADE"), nullable=False, index=True
    )
    credit_note_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("credit_note.id"), nullable=False, index=True
    )
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )

    nominal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    credit_note = relationship("CreditNote", foreign_keys=[credit_note_id])

    __table_args__ = (
        UniqueConstraint(
            "cn_usage_id", "credit_note_id", name="uq_cn_usage_cn_pair"
        ),
        CheckConstraint("nominal > 0", name="cn_usage_cn_nominal_positive"),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
