import uuid
from datetime import datetime, timedelta

import jwt
from flask import current_app
from sqlalchemy import func, or_

from app import db
from app.core.errors import AuthError
from app.core.security import ROLE_PERMISSIONS
from app.models.user import AppUser, AuthEvent, Division, LoginRateLimit, utcnow
from app.services.password_service import DUMMY_HASH, verify_password

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
IP_RATE_LIMIT_MAX_FAILURES = 20
IP_RATE_LIMIT_WINDOW_MINUTES = 10

GENERIC_LOGIN_ERROR = "Incorrect username or password."


def check_ip_rate_limit(ip: str) -> None:
    if not ip:
        return
    cutoff = utcnow() - timedelta(minutes=IP_RATE_LIMIT_WINDOW_MINUTES)
    recent_failures = (
        db.session.query(func.count(LoginRateLimit.id))
        .filter(
            LoginRateLimit.ip == ip,
            LoginRateLimit.attempted_at >= cutoff,
            LoginRateLimit.outcome == "FAILURE",
        )
        .scalar()
        or 0
    )
    if recent_failures >= IP_RATE_LIMIT_MAX_FAILURES:
        raise AuthError(
            "AUTH_RATE_LIMITED",
            f"Terlalu banyak percobaan login yang gagal dari IP ini. Silakan coba lagi dalam {IP_RATE_LIMIT_WINDOW_MINUTES} menit.",
            429,
        )


def record_ip_login_attempt(ip: str, outcome: str = "FAILURE") -> None:
    if not ip:
        return
    try:
        db.session.add(LoginRateLimit(ip=ip, outcome=outcome, attempted_at=utcnow()))
        db.session.commit()
    except Exception:
        db.session.rollback()


def record_auth_event(
    event_type: str,
    outcome: str,
    ip: str,
    user_agent: str,
    user_id: uuid.UUID | None = None,
    username_attempted: str | None = None,
    detail: dict | None = None,
) -> None:
    # Committed here so the row survives when the request ends with an error.
    db.session.add(
        AuthEvent(
            event_type=event_type,
            outcome=outcome,
            user_id=user_id,
            username_attempted=username_attempted,
            ip=ip,
            user_agent=user_agent,
            detail=detail,
        )
    )
    db.session.commit()


def find_user(username_or_email: str) -> AppUser | None:
    value = username_or_email.strip().lower()

    return AppUser.query.filter(
        or_(
            func.lower(AppUser.username) == value,
            func.lower(AppUser.email) == value,
        )
    ).first()


def authenticate_user(
    username: str,
    password: str,
    ip: str,
    user_agent: str,
) -> AppUser:
    check_ip_rate_limit(ip)
    user = find_user(username)

    if user is None:
        # Same cost as a real check, so both failures take equally long.
        verify_password(DUMMY_HASH, password)
        record_ip_login_attempt(ip, "FAILURE")
        record_auth_event(
            "LOGIN_FAILED",
            "FAILURE",
            ip,
            user_agent,
            username_attempted=username,
        )
        raise AuthError("AUTH_INVALID_CREDENTIALS", GENERIC_LOGIN_ERROR, 401)

    _unlock_if_expired(user)

    if user.status == "SUSPENDED":
        record_auth_event("LOGIN_SUSPENDED", "FAILURE", ip, user_agent, user_id=user.id)
        raise AuthError("AUTH_ACCOUNT_SUSPENDED", "Akun Anda telah ditangguhkan (SUSPENDED). Hubungi administrator.", 403)

    if not verify_password(user.password_hash, password):
        record_ip_login_attempt(ip, "FAILURE")
        _register_failed_attempt(user, ip, user_agent)
        raise AuthError("AUTH_INVALID_CREDENTIALS", GENERIC_LOGIN_ERROR, 401)

    _ensure_account_can_login(user, ip, user_agent)

    record_ip_login_attempt(ip, "SUCCESS")
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = utcnow()
    record_auth_event("LOGIN_SUCCESS", "SUCCESS", ip, user_agent, user_id=user.id)

    return user


def _register_failed_attempt(user: AppUser, ip: str, user_agent: str) -> None:
    if user.status != "ACTIVE":
        return

    user.failed_login_count += 1

    if user.failed_login_count >= MAX_FAILED_ATTEMPTS:
        user.status = "LOCKED"
        user.locked_until = utcnow() + timedelta(minutes=LOCKOUT_MINUTES)
        record_auth_event(
            "LOCKED",
            "FAILURE",
            ip,
            user_agent,
            user_id=user.id,
            detail={"failed_attempts": user.failed_login_count},
        )
        raise AuthError(
            "AUTH_ACCOUNT_LOCKED",
            f"Account temporarily locked due too many request. "
            f"Try again in {LOCKOUT_MINUTES} minutes.",
            423,
        )

    record_auth_event(
        "LOGIN_FAILED",
        "FAILURE",
        ip,
        user_agent,
        user_id=user.id,
        detail={"failed_attempts": user.failed_login_count},
    )


def _unlock_if_expired(user: AppUser) -> None:
    if user.status != "LOCKED":
        return

    if user.locked_until is not None and user.locked_until > utcnow():
        return

    user.status = "ACTIVE"
    user.failed_login_count = 0
    user.locked_until = None
    db.session.commit()


def _ensure_account_can_login(user: AppUser, ip: str, user_agent: str) -> None:
    if user.status == "ACTIVE":
        return

    if user.status == "LOCKED":
        minutes_left = _minutes_until(user.locked_until)
        raise AuthError(
            "AUTH_ACCOUNT_LOCKED",
            f"Account temporarily locked. Try again in {minutes_left} minutes.",
            423,
        )

    record_auth_event(
        "LOGIN_FAILED",
        "FAILURE",
        ip,
        user_agent,
        user_id=user.id,
        detail={"status": user.status},
    )
    raise AuthError(
        "AUTH_ACCOUNT_INACTIVE",
        "Your account is inactive. Contact the admin to reactivate it.",
        403,
    )


def _minutes_until(moment: datetime | None) -> int:
    if moment is None:
        return LOCKOUT_MINUTES

    seconds_left = (moment - utcnow()).total_seconds()
    return max(1, int(seconds_left // 60) + 1)


def resolve_active_division(user: AppUser) -> Division | None:
    memberships = sorted(user.division_memberships, key=lambda m: m.division.sort_order)

    if not memberships:
        return None

    for membership in memberships:
        if membership.division_id == user.last_division_id:
            return membership.division

    return memberships[0].division


def generate_access_token(
    user: AppUser,
    session_id: uuid.UUID,
    division_code: str | None,
    permissions: list[str],
) -> str:
    now = utcnow()
    ttl_seconds = current_app.config["JWT_ACCESS_TOKEN_EXPIRES"]

    payload = {
        "sub": str(user.id),
        "sid": str(session_id),
        "ver": user.token_version,
        "div": division_code,
        "perms": permissions,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
        "jti": str(uuid.uuid4()),
    }

    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def resolve_user_permissions(user: AppUser, division: Division | None) -> list[str]:
    if getattr(user, "is_admin", False):
        return ["*"]

    if not division:
        return []

    membership = next(
        (m for m in user.division_memberships if m.division_id == division.id),
        None,
    )
    if not membership:
        return []

    return ROLE_PERMISSIONS.get(membership.role, [])


def create_access_token(user: AppUser, session_id: uuid.UUID) -> str:
    division = resolve_active_division(user)
    perms = resolve_user_permissions(user, division)

    return generate_access_token(
        user,
        session_id,
        division.code if division else None,
        perms,
    )
