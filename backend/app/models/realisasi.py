import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import db


class Realisasi(db.Model):
    __tablename__ = "realisasi"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )
    promo_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("promo.id"), nullable=False, index=True
    )

    periode_month: Mapped[str] = mapped_column(String(7), nullable=False)  # 'YYYY-MM'
    tgl_input: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)

    kategori: Mapped[str] = mapped_column(
        String(50), nullable=False, default="KWITANSI"
    )  # 'KWITANSI','DISKON_PRINCIPAL','DISKON_DISTRIBUTOR','BARANG','KAS','LAINNYA'

    sumber: Mapped[str] = mapped_column(
        String(20), nullable=False, default="KWITANSI"
    )  # 'KWITANSI','IMPORT','MANUAL','LEGACY'

    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batch.id"), nullable=True
    )

    total_bruto: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )
    porsi_principal: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )
    porsi_distributor: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )
    no_nd: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    total_pembanding: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    is_ppn_included: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ppn_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("11.00"), nullable=False
    )
    dpp: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    ppn_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    pph_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), default=Decimal("2.00"), nullable=True)
    pph_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    total_net: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    has_baris: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_claimable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    hidden_reason: Mapped[str | None] = mapped_column(String(50), nullable=True)

    status: Mapped[str] = mapped_column(
        String(20), default="DRAFT", nullable=False
    )  # 'DRAFT','SUBMITTED','APPROVED','REJECTED','CANCELLED'

    catatan: Mapped[str | None] = mapped_column(Text, nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    koreksi_dari_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("realisasi.id"), nullable=True
    )

    # Void / cancellation fields
    void_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    voided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id"), nullable=True
    )
    voided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id"), nullable=False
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

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    baris = relationship(
        "RealisasiBaris", backref="realisasi", cascade="all, delete-orphan", lazy="dynamic"
    )
    nd_items = relationship(
        "RealisasiNd",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="RealisasiNd.created_at.asc()",
    )
    programs = relationship(
        "RealisasiProgram",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="RealisasiProgram.is_primary.desc()",
    )
    promo = relationship("Promo", foreign_keys=[promo_id])
    creator = relationship("AppUser", foreign_keys=[created_by])
    approver = relationship("AppUser", foreign_keys=[approved_by])
    voider = relationship("AppUser", foreign_keys=[voided_by])

    __table_args__ = (
        CheckConstraint(
            "kategori IN ('KWITANSI','DISKON_PRINCIPAL','DISKON_DISTRIBUTOR','BARANG','KAS','LAINNYA')",
            name="realisasi_kategori_check",
        ),
        CheckConstraint(
            "sumber IN ('KWITANSI','IMPORT','MANUAL','LEGACY')",
            name="realisasi_sumber_check",
        ),
        CheckConstraint(
            "status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED','CANCELLED')",
            name="realisasi_status_check",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class RealisasiBaris(db.Model):
    __tablename__ = "realisasi_baris"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    realisasi_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("realisasi.id", ondelete="CASCADE"), nullable=False, index=True
    )
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )
    promo_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("promo.id"), nullable=False, index=True
    )

    promo_entri_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("promo_entri.id"), nullable=True, index=True
    )

    no_invoice: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    no_nd: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    tgl_invoice: Mapped[date | None] = mapped_column(Date, nullable=True)
    outlet_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    outlet_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    salesman: Mapped[str | None] = mapped_column(String(120), nullable=True)
    kode_principal: Mapped[str | None] = mapped_column(String(100), nullable=True)
    jenis_dokumen: Mapped[str | None] = mapped_column(String(50), nullable=True)

    nilai_bruto: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )
    porsi_principal: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )
    porsi_distributor: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )

    nilai_realisasi: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False
    )  # = nominal kwitansi (D4); angka rekap
    nilai_pembanding: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )  # diskon DPC / Amount ND
    nilai_adjustment: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )  # Adjustment Amount ND

    basis_realisasi: Mapped[str] = mapped_column(
        String(20), nullable=False, default="KWITANSI"
    )  # 'KWITANSI','ADJUSTMENT','DISKON','MANUAL'

    qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    satuan: Mapped[str | None] = mapped_column(String(50), nullable=True)
    detail: Mapped[dict | None] = mapped_column(db.JSON, nullable=True)

    import_row_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_row.id"), nullable=True, unique=True
    )
    catatan: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    promo_entri = relationship("PromoEntri", foreign_keys=[promo_entri_id])

    __table_args__ = (
        CheckConstraint(
            "basis_realisasi IN ('KWITANSI','ADJUSTMENT','DISKON','MANUAL')",
            name="realisasi_baris_basis_check",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class RealisasiNd(db.Model):
    __tablename__ = "realisasi_nd"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    realisasi_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("realisasi.id", ondelete="CASCADE"), nullable=False, index=True
    )
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )
    no_nd: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    nilai_pembanding: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    nomor_faktur: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    tanggal_pelunasan_nd: Mapped[date | None] = mapped_column(Date, nullable=True)
    rupiah_pelunasan_nd: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    catatan: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        CheckConstraint(
            "nilai_pembanding IS NULL OR nilai_pembanding >= 0",
            name="realisasi_nd_nilai_pembanding_check",
        ),
        CheckConstraint(
            "rupiah_pelunasan_nd IS NULL OR rupiah_pelunasan_nd >= 0",
            name="realisasi_nd_rupiah_pelunasan_check",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class RealisasiProgram(db.Model):
    __tablename__ = "realisasi_program"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    realisasi_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("realisasi.id", ondelete="CASCADE"), nullable=False, index=True
    )
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )
    promo_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("promo.id"), nullable=False, index=True
    )

    nominal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    promo = relationship("Promo", foreign_keys=[promo_id])

    __table_args__ = (
        CheckConstraint("nominal > 0", name="realisasi_program_nominal_check"),
        UniqueConstraint(
            "realisasi_id",
            "promo_id",
            name="uq_realisasi_program_realisasi_promo",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
