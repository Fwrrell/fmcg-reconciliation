import jwt
import uuid
from datetime import datetime, timezone, timedelta
from flask import current_app
from sqlalchemy import or_

from app import db
from app.models.user import AppUser, AuthEvent, UserDivision, Division
from app.services.password_service import verify_password

def record_auth_event(event_type: str, outcome: str, ip: str, user_agent: str, user_id: uuid.UUID = None, username_attempted: str = None, detail: dict = None):
    event = AuthEvent(
        event_type=event_type,
        outcome=outcome,
        user_id=user_id,
        username_attempted=username_attempted,
        ip=ip,
        user_agent=user_agent,
        detail=detail
    )
    db.session.add(event)
    db.session.commit()

def generate_access_token(user: AppUser, session_id: uuid.UUID, division_code: str, permissions: list) -> str:
    now = datetime.now(timezone.utc)
    ttl = current_app.config.get('JWT_ACCESS_TOKEN_EXPIRES', 900)

    payload = {
        "sub": str(user.id),
        "sid": str(session_id),
        "ver": user.token_version,
        "div": division_code,
        "perms": permissions,
        "iat": now.timestamp(),
        "exp": (now + timedelta(seconds=ttl)).timestamp(),
        "jti": str(uuid.uuid4())
    }

    # JWT Encryption using HS256 with Secret Key from evn
    return jwt.encode(payload, current_app.config['SECRET_KEY'], algorithm="HS256")

def authenticate_user(username_or_email: str, password: str, ip: str, user_agent: str):
    user = AppUser.query.filter(
        or_(
            AppUser.username.ilike(username_or_email),
            AppUser.email.ilike(username_or_email)
        )
    ).first()

    GENERIC_ERROR_MSG = "Username atau password salah."

    if not user:
        record_auth_event("LOGIN_FAILED", "FAILURE", ip, user_agent, username_attempted=username_or_email)
        return None, GENERIC_ERROR_MSG, 401

    if user.status != 'ACTIVE':
        record_auth_event("LOGIN_FAILED", "FAILURE", ip, user_agent, user_id=user.id)
        if user.status == 'LOCKED':
            if user.locked_until and user.locked_until > datetime.now(timezone.utc):
                return None, "Akun dikunci sementara karena terlalu banyak percobaan. Coba lagi nanti.", 423
            else:
                user.status = 'ACTIVE'
                user.failed_login_count = 0
                user.locked_until = None
                db.session.commit()
        else:
            return None, "Akun Anda tidak aktif. Hubungi admin untuk mengaktifkan kembali.", 403

    is_valid = verify_password(user.password_hash, password)

    if not is_valid:
        user.failed_login_count += 1
        db.session.add(user)

        if user.failed_login_count >= 5:
            user.status = 'LOCKED'
            user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=15)
            record_auth_event("LOCKED", "FAILURE", ip, user_agent, user_id=user.id, detail={"reason": "Max attempts reached"})
            db.session.commit()
            return None, "Akun dikunci sementara karena terlalu banyak percobaan. Coba lagi nanti.", 423

        record_auth_event("LOGIN_FAILED", "FAILURE", ip, user_agent, user_id=user.id)
        db.session.commit()
        return None, GENERIC_ERROR_MSG, 401

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = datetime.now(timezone.utc)
    db.session.add(user)

    record_auth_event("LOGIN_SUCCESS", "SUCCESS", ip, user_agent, user_id=user.id)
    db.session.commit()

    return user, None, 200
