import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app import db


class Promo(db.Model):
    __tablename__ = "promo"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False
    )

    jenis_promo: Mapped[str] = mapped_column(String(50), nullable=False)
    kode_promo: Mapped[str] = mapped_column(String(100), nullable=False)
    kode_promo_norm: Mapped[str] = mapped_column(String(100), nullable=False)
    nama_promo: Mapped[str] = mapped_column(String(255), nullable=False)

    periode_type: Mapped[str] = mapped_column(String(20), nullable=False)
    periode_month: Mapped[str | None] = mapped_column(String(7), nullable=True)
    periode_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    periode_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    budget_gross: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    is_ppn_included: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ppn_type: Mapped[str] = mapped_column(
        String(40), default="PPN_KELUARAN", server_default="PPN_KELUARAN", nullable=False
    )
    ppn_rate: Mapped[float] = mapped_column(Numeric(5, 2), default=11.0, nullable=False)
    budget_dpp: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    ppn_amount: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    pph_rate_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("pph_rate.id"), nullable=True
    )
    pph_rate: Mapped[float] = mapped_column(
        Numeric(5, 2), default=0.0, server_default="0.00", nullable=False
    )
    pph_amount: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    budget_soft: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)

    is_claimable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allow_multi_entri: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_entri: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_budget_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    hidden_reason: Mapped[str | None] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", nullable=False)

    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint("division_id", "kode_promo_norm", name="promo_code_uq"),
        CheckConstraint(
            "jenis_promo IN ('OFF_INVOICE', 'ON_INVOICE', 'CASH', 'RETUR', 'REMOVAL')",
            name="jenis_promo_check",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED', 'ARCHIVED')",
            name="promo_status_check",
        ),
        CheckConstraint(
            "max_entri IS NULL OR max_entri >= 1",
            name="promo_max_entri_check",
        ),
        CheckConstraint(
            "ppn_type IN ('PPN_KELUARAN', 'PPN_MASUKAN', 'PPN_DIRECT', 'TANPA_PPN', 'PPN_MASUKAN_SELL_OUT_FFI')",
            name="promo_ppn_type_check",
        ),
    )

    def __init__(self, **kwargs):
        if "max_entri" not in kwargs:
            kwargs["max_entri"] = None if kwargs.get("allow_multi_entri") else 1
        super().__init__(**kwargs)


class PromoCodeAlias(db.Model):
    __tablename__ = "promo_code_alias"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    promo_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("promo.id", ondelete="CASCADE"), nullable=False
    )

    source: Mapped[str] = mapped_column(String(50), nullable=False)
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    code_norm: Mapped[str] = mapped_column(String(100), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        UniqueConstraint("source", "code_norm", name="uq_alias_source_code"),
        CheckConstraint(
            "source IN ('PRINCIPAL_ERP', 'VERMIS_BP', 'KWITANSI', 'LEGACY_LEDGER', 'MONTHLY_BUCKET')",
            name="alias_source_check",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class PromoEntri(db.Model):
    __tablename__ = "promo_entri"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    promo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("promo.id"), nullable=False)
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False
    )

    outlet_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    outlet_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    no_dokumen: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tgl_dokumen: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    periode_month: Mapped[str | None] = mapped_column(String(7), nullable=True)

    nominal: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    is_ppn_included: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    ppn_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ppn_rate: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    dpp_amount: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    ppn_amount: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    kriteria: Mapped[str | None] = mapped_column(String(100), nullable=True)

    confidence_min: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    provenance: Mapped[dict | None] = mapped_column(db.JSON, nullable=True)
    raw_extraction: Mapped[dict | None] = mapped_column(db.JSON, nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(50), nullable=True)

    source: Mapped[str] = mapped_column(String(50), nullable=False)
    document_id: Mapped[uuid.UUID | None] = mapped_column(db.Uuid, nullable=True)

    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id"), nullable=False
    )

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    hidden_reason: Mapped[str | None] = mapped_column(String(50), nullable=True)

    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id"), nullable=True
    )
    reject_reason: Mapped[str | None] = mapped_column(db.Text, nullable=True)

    pph_rate_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("pph_rate.id"), nullable=True
    )
    pph_rate: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    pph_amount: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        CheckConstraint("nominal > 0", name="entri_nominal_check"),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED')",
            name="entri_status_check",
        ),
        CheckConstraint(
            "source IN ('SCAN', 'BULK_SCAN', 'MANUAL', 'IMPORT')",
            name="entri_source_check",
        ),
        CheckConstraint(
            "ppn_type IS NULL OR ppn_type IN ('PPN_KELUARAN', 'PPN_MASUKAN', 'PPN_DIRECT', 'TANPA_PPN', 'PPN_MASUKAN_SELL_OUT_FFI')",
            name="entri_ppn_type_check",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
