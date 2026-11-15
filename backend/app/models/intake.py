import uuid
from datetime import datetime, timezone
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Integer, BigInteger, Numeric, DateTime, ForeignKey
from sqlalchemy.sql.schema import CheckConstraint, UniqueConstraint
from app import db

class IntakeJob(db.Model):
    __tablename__ = 'intake_job'

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    division_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('division.id'), nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey('app_user.id'), nullable=False)

    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default='QUEUED', nullable=False)

    total_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    done_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    batch_size: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    concurrency: Mapped[int] = mapped_column(Integer, default=2, nullable=False)

    paused_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tokens_used: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    cost_estimate: Mapped[float] = mapped_column(Numeric(12, 4), default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
      CheckConstraint("kind IN ('SINGLE', 'BULK')", name='job_kind_check'),
      CheckConstraint("status IN ('QUEUED', 'RUNNING', 'PAUSED', 'COMPLETED', 'FAILED', 'CANCELLED')", name='job_status_check')
    )

    def __init__(self, **kwargs):
      super().__init__(**kwargs)


class IntakeItem(db.Model):
    __tablename__ = 'intake_item'

    id: Mapped[uuid.UUID] = mapped_column(db.Uuid, primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('intake_job.id', ondelete='CASCADE'), nullable=False)
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('document.id'), nullable=True)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)

    status: Mapped[str] = mapped_column(String(30), default='QUEUED', nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(db.Text, nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    draft: Mapped[dict | None] = mapped_column(db.JSON, nullable=True)
    provenance: Mapped[dict | None] = mapped_column(db.JSON, nullable=True)

    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_in: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_out: Mapped[int | None] = mapped_column(Integer, nullable=True)

    promo_entri_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('promo_entri.id'), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint('job_id', 'seq', name='uq_job_seq'),
        CheckConstraint("status IN ('QUEUED', 'PROCESSING', 'EXTRACTED', 'NEED_REVIEW', 'SUBMITTED', 'FAILED', 'SKIPPED_DUPLICATE', 'CANCELLED')", name='item_status_check'),
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


class RateBucket(db.Model):
    __tablename__ = 'rate_bucket'

    key: Mapped[str] = mapped_column(String(100), primary_key=True) # Contoh: 'deepseek:vision'
    tokens: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False)
    refilled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
