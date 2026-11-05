import uuid
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import db


# Users
class AppUser(db.Model):
    __tablename__ = "app_user"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(
        String(120), unique=True, nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # status_enum: INVITED, ACTIVE, SUSPENDED, LOCKED
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="INVITED")

    # flag admin
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # UX: last division accessed
    last_division_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("division.id"), nullable=True
    )

    # timestamp
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    division_memberships: Mapped[list["UserDivision"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        foreign_keys="UserDivision.user_id",
    )
    sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<User {self.username} ({self.status})>"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


# Divisi (Principal)
class Division(db.Model):
    __tablename__ = "division"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    principal: Mapped[str | None] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    memberships: Mapped[list["UserDivision"]] = relationship(
        back_populates="division", cascade="all, delete-orphan"
    )


# Role
class UserDivision(db.Model):
    __tablename__ = "user_division"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id"), nullable=False
    )
    division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("division.id"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(50), nullable=False)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id"), nullable=True
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        UniqueConstraint("user_id", "division_id", name="uq_user_division"),
    )
    user: Mapped["AppUser"] = relationship(
        back_populates="division_memberships", foreign_keys=[user_id]
    )
    division: Mapped["Division"] = relationship(back_populates="memberships")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


# Session (refresh token)
class AuthSession(db.Model):
    __tablename__ = "auth_session"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id"), nullable=False
    )
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    refresh_hash: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    rotated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    idle_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ip: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(Text)

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_reason: Mapped[str | None] = mapped_column(String(255))

    user: Mapped["AppUser"] = relationship(back_populates="sessions")

# Auth Audit logs
class AuthEvent(db.Model):
    __tablename__ = "auth_event"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True
    )

    event_type: Mapped[str] = mapped_column(String(50), nullable=False) # LOGIN_SUCCESS, REFRESH_REUSE_DETECTED, dll.
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)    # SUCCESS, FAILURE

    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("app_user.id"), nullable=True)
    username_attempted: Mapped[str | None] = mapped_column(String(120), nullable=True)
    division_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("division.id"), nullable=True)

    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(100), nullable=True)

    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    user: Mapped["AppUser | None"] = relationship(back_populates="auth_events")

    def __repr__(self):
        return f"<AuthEvent {self.event_type} {self.outcome}>"
