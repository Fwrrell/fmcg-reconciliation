import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import db


class PromoAudit(db.Model):
    __tablename__ = "promo_audit"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )

    entity: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # 'promo' atau 'promo_entri'
    entity_id: Mapped[uuid.UUID] = mapped_column(db.Uuid, nullable=False)

    action: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # 'CREATE', 'UPDATE', 'SUBMIT', 'APPROVE', 'REJECT'

    field: Mapped[str | None] = mapped_column(String(100), nullable=True)
    old_value: Mapped[str | None] = mapped_column(db.Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(db.Text, nullable=True)

    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id"), nullable=True
    )
    division_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("division.id"), nullable=True
    )

    request_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    detail: Mapped[dict | None] = mapped_column(db.JSON, nullable=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
