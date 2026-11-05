import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from flask import current_app

from app import db
from app.core.errors import AuthError
from app.models.user import AppUser, AuthSession, utcnow
from app.services.auth_service import record_auth_event

GRACE_SECONDS = 30


@dataclass(frozen=True)
class IssuedSession:
    session: AuthSession
    token: str


def hash_token(plain_token: str) -> str:
    return hashlib.sha256(plain_token.encode("utf-8")).hexdigest()


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def create_session(user_id: uuid.UUID, ip: str, user_agent: str) -> IssuedSession:
    now = utcnow()
    token = generate_token()

    session = AuthSession(
        user_id=user_id,
        family_id=uuid.uuid4(),
        refresh_hash=hash_token(token),
        created_at=now,
        last_used_at=now,
        expires_at=now + timedelta(seconds=current_app.config["REFRESH_ABSOLUTE_TTL"]),
        idle_expires_at=now + timedelta(seconds=current_app.config["REFRESH_IDLE_TTL"]),
        ip=ip,
        user_agent=user_agent,
    )

    db.session.add(session)
    db.session.commit()

    return IssuedSession(session=session, token=token)


def validate_session(plain_token: str, ip: str, user_agent: str) -> IssuedSession:
    if not plain_token:
        raise AuthError("AUTH_SESSION_EXPIRED", "Sesi tidak ditemukan.", 401)

    session = AuthSession.query.filter_by(refresh_hash=hash_token(plain_token)).first()
    now = utcnow()

    if session is None:
        raise AuthError("AUTH_SESSION_EXPIRED", "Sesi tidak ditemukan.", 401)

    if session.revoked_at is not None:
        raise AuthError("AUTH_SESSION_REVOKED", "Sesi sudah dicabut.", 401)

    if session.rotated_at is not None:
        _handle_reuse(session, now, ip, user_agent)

    if now >= session.expires_at or now >= session.idle_expires_at:
        session.revoked_at = now
        session.revoked_reason = "EXPIRED"
        db.session.commit()
        raise AuthError("AUTH_SESSION_EXPIRED", "Sesi sudah berakhir.", 401)

    return _rotate(session, now, ip, user_agent)


def _handle_reuse(
    session: AuthSession,
    now: datetime,
    ip: str,
    user_agent: str,
) -> None:
    within_grace = (now - session.rotated_at).total_seconds() <= GRACE_SECONDS

    if within_grace:
        # A second tab already received the new cookie; do not revoke the family.
        raise AuthError("AUTH_SESSION_EXPIRED", "Sesi sudah diperbarui. Coba lagi.", 401)

    AuthSession.query.filter_by(family_id=session.family_id, revoked_at=None).update(
        {"revoked_at": now, "revoked_reason": "REUSE_DETECTED"}
    )

    user = db.session.get(AppUser, session.user_id)
    if user is not None:
        user.token_version += 1

    record_auth_event(
        "REFRESH_REUSE_DETECTED",
        "FAILURE",
        ip,
        user_agent,
        user_id=session.user_id,
    )
    raise AuthError(
        "AUTH_SESSION_REVOKED",
        "Aktivitas mencurigakan. Silakan masuk kembali.",
        401,
    )


def _rotate(
    session: AuthSession,
    now: datetime,
    ip: str,
    user_agent: str,
) -> IssuedSession:
    token = generate_token()

    session.rotated_at = now
    session.last_used_at = now

    new_session = AuthSession(
        user_id=session.user_id,
        family_id=session.family_id,
        refresh_hash=hash_token(token),
        created_at=now,
        last_used_at=now,
        expires_at=session.expires_at,
        idle_expires_at=now + timedelta(seconds=current_app.config["REFRESH_IDLE_TTL"]),
        ip=ip,
        user_agent=user_agent,
    )

    db.session.add(new_session)
    record_auth_event("REFRESH", "SUCCESS", ip, user_agent, user_id=session.user_id)

    return IssuedSession(session=new_session, token=token)


def revoke_session(plain_token: str, ip: str, user_agent: str) -> None:
    if not plain_token:
        return

    session = AuthSession.query.filter_by(refresh_hash=hash_token(plain_token)).first()

    if session is None or session.revoked_at is not None:
        return

    session.revoked_at = utcnow()
    session.revoked_reason = "LOGOUT"
    record_auth_event("LOGOUT", "SUCCESS", ip, user_agent, user_id=session.user_id)
