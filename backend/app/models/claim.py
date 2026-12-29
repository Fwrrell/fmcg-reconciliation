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


class Claim(db.Model):
    __tablename__ = "claim"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )

    no_claim: Mapped[str] = mapped_column(String(100), nullable=False)
    no_claim_norm: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    tgl_claim: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)

    total_claim: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False
    )  # dihitung: dpp + ppn_amount - pph_amount (D7)

    is_ppn_included: Mapped[bool | None] = mapped_column(Boolean, default=True)
    ppn_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ppn_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), default=Decimal("11.00"))
    dpp: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    ppn_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    pph_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), default=Decimal("2.00"))
    pph_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    total_net: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    amount_approved: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    selisih: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)  # amount_approved - total_claim

    status: Mapped[str] = mapped_column(
        String(20), default="DRAFT", nullable=False
    )  # 'DRAFT','SUBMITTED','APPROVED','REJECTED'

    principal_status: Mapped[str] = mapped_column(
        String(30), default="BELUM_DIAJUKAN", nullable=False
    )  # 'BELUM_DIAJUKAN','DIAJUKAN','DIVERIFIKASI','DISETUJUI','DITOLAK'

    status_source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tgl_pengajuan: Mapped[date | None] = mapped_column(Date, nullable=True)
    tgl_keputusan: Mapped[date | None] = mapped_column(Date, nullable=True)
    no_surat_tolakan: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tgl_surat_tolakan: Mapped[date | None] = mapped_column(Date, nullable=True)
    resi: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tgl_terima: Mapped[date | None] = mapped_column(Date, nullable=True)
    catatan: Mapped[str | None] = mapped_column(Text, nullable=True)
    principal_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    sumber: Mapped[str] = mapped_column(
        String(20), default="MANUAL", nullable=False
    )  # 'IMPORT','MANUAL','LEGACY'
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batch.id"), nullable=True
    )
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    hidden_reason: Mapped[str | None] = mapped_column(String(50), nullable=True)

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
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    programs = relationship(
        "ClaimProgram", backref="claim", cascade="all, delete-orphan", lazy="joined"
    )
    baris = relationship(
        "ClaimBaris", backref="claim", cascade="all, delete-orphan", lazy="dynamic"
    )
    aliases = relationship(
        "ClaimNoAlias", backref="claim", cascade="all, delete-orphan", lazy="dynamic"
    )
    alokasi = relationship(
        "ClaimAlokasi", backref="claim", cascade="all, delete-orphan", lazy="dynamic"
    )

    __table_args__ = (
        UniqueConstraint("division_id", "no_claim_norm", name="uq_claim_div_no_norm"),
        CheckConstraint(
            "status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED')",
            name="claim_status_check",
        ),
        CheckConstraint(
            "principal_status IN ('BELUM_DIAJUKAN','DIAJUKAN','DIVERIFIKASI','DISETUJUI','DITOLAK')",
            name="claim_principal_status_check",
        ),
        CheckConstraint(
            "sumber IN ('IMPORT','MANUAL','LEGACY')",
            name="claim_sumber_check",
        ),
        CheckConstraint(
            "ppn_type IS NULL OR ppn_type IN ('PPN_KELUARAN', 'PPN_MASUKAN', 'PPN_DIRECT', 'TANPA_PPN', 'PPN_MASUKAN_SELL_OUT_FFI', 'MIXED')",
            name="claim_ppn_type_check",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class ClaimProgram(db.Model):
    __tablename__ = "claim_program"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("claim.id", ondelete="CASCADE"), nullable=False, index=True
    )
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )
    promo_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("promo.id"), nullable=False, index=True
    )

    nominal: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False
    )
    ppn_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ppn_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    dpp: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    ppn_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    pph_rate_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("pph_rate.id"), nullable=True
    )
    pph_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    pph_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    promo = relationship("Promo", foreign_keys=[promo_id])

    __table_args__ = (
        UniqueConstraint("claim_id", "promo_id", name="uq_claim_program_claim_promo"),
        CheckConstraint("nominal > 0", name="claim_program_nominal_positive"),
        CheckConstraint(
            "ppn_type IS NULL OR ppn_type IN ('PPN_KELUARAN', 'PPN_MASUKAN', 'PPN_DIRECT', 'TANPA_PPN', 'PPN_MASUKAN_SELL_OUT_FFI')",
            name="claim_program_ppn_type_check",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class ClaimBaris(db.Model):
    __tablename__ = "claim_baris"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("claim.id", ondelete="CASCADE"), nullable=False, index=True
    )
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )

    no_invoice: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    tgl_invoice: Mapped[date | None] = mapped_column(Date, nullable=True)
    outlet_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    outlet_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    dpp_distributor: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    ppn_distributor: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    pph_distributor: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    dpp_outlet: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    ppn_outlet: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    pph_outlet: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    amount_diajukan: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    amount_approved: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    import_row_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_row.id"), nullable=True, unique=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class ClaimNoAlias(db.Model):
    __tablename__ = "claim_no_alias"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("claim.id", ondelete="CASCADE"), nullable=False, index=True
    )
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )

    source: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # 'PRINCIPAL_TRANS','DISTRIBUTOR_CLAIM','SAP_DOC','DMS_CLAIM','LEGACY'
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    code_norm: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        UniqueConstraint("division_id", "source", "code_norm", name="uq_claim_alias_source_code"),
        CheckConstraint(
            "source IN ('PRINCIPAL_TRANS','DISTRIBUTOR_CLAIM','SAP_DOC','DMS_CLAIM','LEGACY')",
            name="claim_alias_source_check",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class ClaimAlokasi(db.Model):
    __tablename__ = "claim_alokasi"

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False, index=True
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("claim.id", ondelete="CASCADE"), nullable=False, index=True
    )
    realisasi_baris_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("realisasi_baris.id"), nullable=True, index=True
    )
    promo_entri_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("promo_entri.id"), nullable=True, index=True
    )

    nominal: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False
    )
    catatan: Mapped[str | None] = mapped_column(Text, nullable=True)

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

    realisasi_baris = relationship("RealisasiBaris", foreign_keys=[realisasi_baris_id])
    promo_entri = relationship("PromoEntri", foreign_keys=[promo_entri_id])

    __table_args__ = (
        UniqueConstraint("claim_id", "realisasi_baris_id", name="uq_claim_alokasi_claim_baris"),
        UniqueConstraint("claim_id", "promo_entri_id", name="uq_claim_alokasi_claim_entri"),
        CheckConstraint("nominal > 0", name="claim_alokasi_nominal_positive"),
        CheckConstraint(
            "(realisasi_baris_id IS NOT NULL) OR (promo_entri_id IS NOT NULL)",
            name="ck_claim_alokasi_target",
        ),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
