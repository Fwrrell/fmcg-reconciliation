import uuid
from functools import wraps

import jwt
from flask import current_app, g, request

from app import db
from app.core.errors import AuthError
from app.models.user import AppUser


def require_auth(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        claims = _read_claims()

        g.current_user = _load_user(claims)
        g.token_claims = claims

        return view(*args, **kwargs)

    return wrapper


def _read_claims() -> dict:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")

    if scheme.lower() != "bearer" or not token:
        raise AuthError("AUTH_TOKEN_MISSING", "Access Token not found.", 401)

    try:
        return jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise AuthError("AUTH_TOKEN_EXPIRED", "Session has been ended.", 401)
    except jwt.InvalidTokenError:
        raise AuthError("AUTH_TOKEN_INVALID", "Invalid Token.", 401)


def _load_user(claims: dict) -> AppUser:
    try:
        user_id = uuid.UUID(claims["sub"])
    except (KeyError, ValueError):
        raise AuthError("AUTH_TOKEN_INVALID", "Invalid Token.", 401)

    user = db.session.get(AppUser, user_id)

    if user is None:
        raise AuthError("AUTH_TOKEN_INVALID", "Invalid Token.", 401)

    if claims.get("ver") != user.token_version:
        raise AuthError("AUTH_TOKEN_REVOKED", "Session is no longer valid.", 401)

    if user.status != "ACTIVE":
        raise AuthError("AUTH_ACCOUNT_INACTIVE", "Your account is inactive.", 403)

    return user
