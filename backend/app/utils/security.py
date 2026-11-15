import uuid
from functools import wraps

import jwt
from flask import current_app, g, jsonify, request

from app import db
from app.models.user import AppUser

ROLE_PERMISSIONS = {
    "DIVISION_ADMIN": [
        "promo.read",
        "promo.create",
        "promo.approve",
        "promo.master.write",
        "promo.export",
    ],
    "FINANCE_STAFF": ["promo.read", "promo.create", "promo.export"],
    "APPROVER": ["promo.read", "promo.approve", "promo.export"],
    "AUDITOR": ["promo.read", "promo.export"],
}


def require_auth(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return jsonify(
                {
                    "error": {
                        "code": "AUTH_MISSING",
                        "message": "Token akses tidak ditemukan.",
                    }
                }
            ), 401

        token = auth_header.split(" ")[1]
        try:
            secret = current_app.config.get("SECRET_KEY", "super-secret-key-sementara")
            claims = jwt.decode(token, secret, algorithms=["HS256"])

            # Cari user di database
            user = db.session.get(AppUser, uuid.UUID(claims["sub"]))
            if not user or user.status != "ACTIVE":
                return jsonify(
                    {
                        "error": {
                            "code": "AUTH_INVALID",
                            "message": "Akun tidak ditemukan atau tidak aktif.",
                        }
                    }
                ), 401

            g.user = user
            g.token_claims = claims

            return f(*args, **kwargs)

        except jwt.ExpiredSignatureError:
            return jsonify(
                {"error": {"code": "AUTH_EXPIRED", "message": "Sesi telah berakhir."}}
            ), 401
        except (jwt.PyJWTError, KeyError, ValueError):
            # hanya error token yang dianggap 401, error program lain dibiarkan
            # naik supaya kelihatan saat development
            return jsonify(
                {"error": {"code": "AUTH_ERROR", "message": "Token tidak valid."}}
            ), 401

    return decorated_function


def require_permission(required_permission: str):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user = getattr(g, "user", None)
            if not user:
                return jsonify(
                    {
                        "error": {
                            "code": "AUTH_ERROR",
                            "message": "Belum terautentikasi.",
                        }
                    }
                ), 401

            if getattr(user, "is_admin", False):
                return f(*args, **kwargs)

            claims = getattr(g, "token_claims", {})
            user_perms = claims.get("perms", [])

            if not user_perms:
                for membership in user.division_memberships:
                    user_perms.extend(ROLE_PERMISSIONS.get(membership.role, []))

            if required_permission not in user_perms:
                return jsonify(
                    {
                        "error": {
                            "code": "FORBIDDEN",
                            "message": "Anda tidak memiliki izin (permission) ini.",
                        }
                    }
                ), 403

            return f(*args, **kwargs)

        return decorated_function

    return decorator
