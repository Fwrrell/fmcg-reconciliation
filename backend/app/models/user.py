import uuid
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
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AppUser(db.Model):
    __tablename__ = "app_user"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # INVITED, ACTIVE, LOCKED, SUSPENDED
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="INVITED")

    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    token_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    failed_login_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    last_division_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("division.id"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    division_memberships: Mapped[list["UserDivision"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        foreign_keys="UserDivision.user_id",
    )
    sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    auth_events: Mapped[list["AuthEvent"]] = relationship(back_populates="user")
    password_tokens: Mapped[list["PasswordToken"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        foreign_keys="PasswordToken.user_id",
    )

    def __repr__(self) -> str:
        return f"<AppUser {self.username} ({self.status})>"


class Division(db.Model):
    __tablename__ = "division"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    principal: Mapped[str | None] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    memberships: Mapped[list["UserDivision"]] = relationship(
        back_populates="division", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Division {self.code}>"


class UserDivision(db.Model):
    __tablename__ = "user_division"

    ROLE_CHOICES = ("DIVISION_ADMIN", "FINANCE_STAFF", "APPROVER", "AUDITOR")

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
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        UniqueConstraint("user_id", "division_id", name="uq_user_division"),
    )

    user: Mapped["AppUser"] = relationship(
        back_populates="division_memberships", foreign_keys=[user_id]
    )
    division: Mapped["Division"] = relationship(back_populates="memberships")

    def __repr__(self) -> str:
        return f"<UserDivision {self.user_id} / {self.division_id} ({self.role})>"


class AuthSession(db.Model):
    __tablename__ = "auth_session"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id"), nullable=False
    )
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    refresh_hash: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    rotated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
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

    def __repr__(self) -> str:
        state = "revoked" if self.revoked_at else "active"
        return f"<AuthSession {self.id} ({state})>"


class AuthEvent(db.Model):
    __tablename__ = "auth_event"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )

    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app_user.id"), nullable=True, index=True
    )
    username_attempted: Mapped[str | None] = mapped_column(String(120), nullable=True)
    division_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("division.id"), nullable=True
    )

    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    user: Mapped["AppUser | None"] = relationship(back_populates="auth_events")

    def __repr__(self) -> str:
        return f"<AuthEvent {self.event_type} {self.outcome}>"


class PasswordToken(db.Model):
    __tablename__ = "password_token"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # INVITE, RESET
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped["AppUser"] = relationship(
        back_populates="password_tokens", foreign_keys=[user_id]
    )

    def __repr__(self) -> str:
        return f"<PasswordToken {self.kind} user={self.user_id} used={bool(self.used_at)}>"


class LoginRateLimit(db.Model):
    __tablename__ = "login_rate_limit"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ip: Mapped[str] = mapped_column(String(45), nullable=False, index=True)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    outcome: Mapped[str] = mapped_column(String(20), default="FAILURE")

    def __repr__(self) -> str:
        return f"<LoginRateLimit ip={self.ip} at={self.attempted_at}>"

