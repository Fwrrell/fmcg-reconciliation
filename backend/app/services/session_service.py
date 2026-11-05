import secrets
import hashlib
import uuid
from datetime import datetime, timezone, timedelta
from flask import current_app

from app import db
from app.models.user import AuthSession, AppUser
from app.services.auth_service import record_auth_event

def _hash_token(plain_token: str) -> str:
    # encrypt refresh token using SHA256 before store to DB
    return hashlib.sha256(plain_token.encode('utf-8')).hexdigest()

def _generate_plain_token() -> str:
    return secrets.token_urlsafe(32)

def create_session(user_id: uuid.UUID, ip: str, user_agent: str) -> str:
    plain_token = _generate_plain_token()
    token_hash = _hash_token(plain_token)
    now = datetime.now(timezone.utc)

    idle_ttl = current_app.config.get('REFRESH_IDLE_TTL', 3600)
    abs_ttl = current_app.config.get('REFRESH_ABSOLUTE_TTL', 43200)

    new_session = AuthSession(
      user_id = user_id,
      family_id = uuid.uuid4(),
      refresh_hash = token_hash,
      created_at = now,
      last_used = now,
      expires_at = now + timedelta(seconds=abs_ttl),
      idle_expires_at = now + timedelta(seconds=idle_ttl),
      ip = ip,
      user_agent = user_agent
    )

    db.session.add(new_session)
    db.session.commit()

    return plain_token

def validate_session(plain_token: str, ip: str, user_agent: str):
    # check validity refresh token, if valid -> rotate to new token
    # else remove all session
    token_hash = _hash_token(plain_token)
    session = AuthSession.query.filter_by(refresh_hash = token_hash).first()
    now = datetime.now(timezone.utc)

    if not session:
      return False, None, None, "Session not found."

    if session.revoked_at:
      return False, None, None, "Session has been revoked"

    # Reuse Detection
    # if this token has been already rotated
    if session.rotated_at:
        grace_period_end = session.rotated_at + timedelta(seconds=30)
        # give tolerance 30s
        if now > grace_period_end:
          AuthSession.query.filter_by(family_id=session.family_id, revoked_at=None).update({
            "revoked_at": now,
            "revoked_reason": "REUSE_DETECTED"
          })
          record_auth_event("REFRESH_REUSE_DETECTED", "FAILURE", ip, user_agent, user_id=session.user_id)
          db.session.commit()

          user = sessior.user
          user.token_version += 1
          db.session.commit()

          return False, None, None, "Suspicious Activity. Please Log In again."

    if now > session.idle_expires_at or now > session.expires_at:
        session.revoked_at = now
        session.revoked_reason = "EXPIRED"
        db.session.commit()
        return False, None, None, "Your session has ended."

    new_plain_token = _generate_plain_token()
    new_token_hash = _hash_token(new_plain_token)

    idle_ttl = current_app.config.get("REFRESH_IDLE_TTL", 3600)

    session.rotated_at = now

    new_session = AuthSession(
      user_id = session.user_id,
      family_id = session.family_id,
      refresh_hash = new_token_hash,
      created_at = now,
      last_used_at = now,
      expires_at = session.expires_at,
      idle_expires_at = now + timedelta(seconds = idle_ttl),
      ip = ip,
      user_agent = user_agent
    )

    db.session.add(session)
    db.session.add(new_session)

    record_auth_event("REFRESH", "SUCCESS", ip, user_agent, user_id=session.user_id)
    db.session.commit()

    return True, new_plain_token, session.user_id, None

def revoke_session(plain_token: str, ip: str, user_agent: str):
    if not plain_token:
        return

    token_hash = _hash_token(plain_token)
    session  = AuthSession.query.filter_by(refresh_hash = token_hash).first()

    if session and not session.revoked_at:
      session.revoked_at = datetime.now(timezone.utc)
      session.revoked_reason = "LOGOUT"
      record_auth_event("LOGOUT", "SUCCESS", ip, user_agent, user_id=session.user_id)
      db.session.commit()
