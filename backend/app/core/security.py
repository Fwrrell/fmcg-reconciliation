import uuid
from functools import wraps

import jwt
from flask import current_app, g, request

from app import db
from app.core.errors import AuthError
from app.models.user import AppUser

ROLE_PERMISSIONS = {
    "SUPERADMIN": [
        "*",
        "promo.read",
        "promo.create",
        "promo.approve",
        "promo.master.write",
        "promo.export",
        "team.read",
        "team.write",
        "audit.read",
        "entri.write",
        "monitoring.read",
        "approval.read",
        "realisasi.read",
        "realisasi.export",
        "realisasi.create",
        "realisasi.approve",
        "claim.read",
        "claim.export",
        "claim.create",
        "claim.approve",
        "claim.principal",
        "claim.allocate",
        "rekap.read",
        "rekap.export",
        "cn.read",
        "cn.write",
        "cn.approve",
        "cn.usage",
        "cn.export",
    ],
    "ADMIN": [
        "promo.read",
        "promo.create",
        "promo.approve",
        "promo.master.write",
        "promo.export",
        "team.read",
        "team.write",
        "audit.read",
        "entri.write",
        "monitoring.read",
        "approval.read",
        "realisasi.read",
        "realisasi.export",
        "realisasi.create",
        "realisasi.approve",
        "claim.read",
        "claim.export",
        "claim.create",
        "claim.approve",
        "claim.principal",
        "claim.allocate",
        "rekap.read",
        "rekap.export",
        "cn.read",
        "cn.write",
        "cn.approve",
        "cn.usage",
        "cn.export",
    ],
    "STAFF": [
        "promo.read",
        "promo.create",
        "promo.export",
        "entri.write",
        "monitoring.read",
        "realisasi.read",
        "realisasi.export",
        "realisasi.create",
        "claim.read",
        "claim.export",
        "claim.create",
        "claim.principal",
        "claim.allocate",
        "rekap.read",
        "cn.read",
        "cn.write",
        "cn.usage",
        "cn.export",
    ],
    "DIVISION_ADMIN": [
        "promo.read",
        "promo.create",
        "promo.approve",
        "promo.master.write",
        "promo.export",
        "team.read",
        "team.write",
        "audit.read",
        "entri.write",
        "monitoring.read",
        "approval.read",
        "realisasi.read",
        "realisasi.export",
        "realisasi.create",
        "realisasi.approve",
        "claim.read",
        "claim.export",
        "claim.create",
        "claim.approve",
        "claim.principal",
        "claim.allocate",
        "rekap.read",
        "rekap.export",
        "cn.read",
        "cn.write",
        "cn.approve",
        "cn.usage",
        "cn.export",
    ],
    "FINANCE_STAFF": [
        "promo.read",
        "promo.create",
        "promo.export",
        "entri.write",
        "monitoring.read",
        "realisasi.read",
        "realisasi.export",
        "realisasi.create",
        "claim.read",
        "claim.export",
        "claim.create",
        "claim.principal",
        "claim.allocate",
        "rekap.read",
        "cn.read",
        "cn.write",
        "cn.usage",
        "cn.export",
    ],
    "APPROVER": [
        "promo.read",
        "promo.approve",
        "promo.export",
        "approval.read",
        "monitoring.read",
        "realisasi.read",
        "realisasi.export",
        "realisasi.approve",
        "claim.read",
        "claim.export",
        "claim.approve",
        "rekap.read",
        "cn.read",
        "cn.approve",
        "cn.usage",
        "cn.export",
    ],
    "AUDITOR": [
        "promo.read",
        "promo.export",
        "audit.read",
        "monitoring.read",
        "realisasi.read",
        "realisasi.export",
        "claim.read",
        "claim.export",
        "rekap.read",
        "cn.read",
        "cn.usage",
        "cn.export",
    ],
}


def assert_division_access(user: AppUser, division_id: uuid.UUID) -> None:
    if getattr(user, "is_admin", False):
        return
    user_div_ids = [m.division_id for m in user.division_memberships]
    if division_id not in user_div_ids:
        raise AuthError("FORBIDDEN", "Anda tidak memiliki akses ke divisi ini.", 403)


def require_auth(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        claims = _read_claims()
        user = _load_user(claims)

        g.current_user = user
        g.user = user
        g.token_claims = claims

        return view(*args, **kwargs)

    return wrapper


def require_permission(required_permission: str):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = getattr(g, "current_user", None) or getattr(g, "user", None)
            if not user:
                raise AuthError("AUTH_ERROR", "Unauthenticated.", 401)

            if getattr(user, "is_admin", False):
                return view(*args, **kwargs)

            claims = getattr(g, "token_claims", {})
            user_perms = claims.get("perms", [])

            # Fallback if perms is not in token claims
            if not user_perms:
                active_div_id = getattr(user, "last_division_id", None)
                for membership in user.division_memberships:
                    if active_div_id is None or membership.division_id == active_div_id:
                        user_perms.extend(ROLE_PERMISSIONS.get(membership.role, []))

            if required_permission not in user_perms and "*" not in user_perms:
                raise AuthError("FORBIDDEN", "You do not have permission for this action.", 403)

            return view(*args, **kwargs)

        return wrapper

    return decorator


def require_platform_admin(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = getattr(g, "current_user", None) or getattr(g, "user", None)
        if not user or not getattr(user, "is_admin", False):
            raise AuthError("FORBIDDEN", "Platform administrator privilege required.", 403)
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
