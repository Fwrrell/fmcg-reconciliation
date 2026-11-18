import hashlib
import uuid

from flask import Blueprint, Response, current_app, g, jsonify, request

from app import db
from app.core.errors import ApiError, AuthError
from app.core.security import require_auth
from app.models.user import AppUser, AuthSession, Division, PasswordToken, utcnow
from app.services.auth_service import (
    authenticate_user,
    create_access_token,
    resolve_active_division,
)
from app.services.password_service import check_password_policy, hash_password, verify_password
from app.services.session_service import (
    create_session,
    revoke_session,
    validate_session,
)

# register_blueprint(url_prefix=...) would replace this prefix instead of
# adding to it, so the full path is defined here.
auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

USERNAME_MAX_LENGTH = 120
PASSWORD_MAX_LENGTH = 128


def _client_ip() -> str:
    return request.remote_addr or ""


def _user_agent() -> str:
    return request.headers.get("User-Agent", "")


def _read_credentials() -> tuple[str, str]:
    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        raise ApiError("AUTH_BAD_REQUEST", "The body must be in JSON format.", 400)

    username = payload.get("username")
    password = payload.get("password")

    if not isinstance(username, str) or not isinstance(password, str):
        raise ApiError("AUTH_BAD_REQUEST", "Username and password must be filled in.", 400)

    username = username.strip()

    if not username or not password:
        raise ApiError("AUTH_BAD_REQUEST", "Username and password must be filled in.", 400)

    if len(username) > USERNAME_MAX_LENGTH or len(password) > PASSWORD_MAX_LENGTH:
        raise ApiError("AUTH_BAD_REQUEST", "Username and password is too long.", 400)

    return username, password


def _serialize_user(user: AppUser) -> dict:
    return {
        "id": str(user.id),
        "username": user.username,
        "full_name": user.full_name,
        "status": user.status,
        # The UI gates platform-only screens on this flag; division admins must not see them.
        "is_admin": user.is_admin,
    }


def _serialize_divisions(user: AppUser) -> list[dict]:
    memberships = sorted(user.division_memberships, key=lambda item: item.division.sort_order)

    return [
        {
            "id": str(membership.division.id),
            "code": membership.division.code,
            "label": membership.division.label,
            "role": membership.role,
        }
        for membership in memberships
    ]


def _find_division(user: AppUser, code: str | None) -> Division | None:
    if not code:
        return None

    for membership in user.division_memberships:
        if membership.division.code == code:
            return membership.division

    return None


def _refresh_token_from_cookie() -> str:
    return request.cookies.get(current_app.config["REFRESH_COOKIE_NAME"], "")


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        current_app.config["REFRESH_COOKIE_NAME"],
        token,
        httponly=True,
        secure=current_app.config["COOKIE_SECURE"],
        samesite=current_app.config["COOKIE_SAMESITE"],
        path="/api/auth",
        max_age=current_app.config["REFRESH_IDLE_TTL"],
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        current_app.config["REFRESH_COOKIE_NAME"],
        path="/api/auth",
        httponly=True,
        secure=current_app.config["COOKIE_SECURE"],
        samesite=current_app.config["COOKIE_SAMESITE"],
    )


@auth_bp.route("/login", methods=["POST"])
def login():
    username, password = _read_credentials()

    user = authenticate_user(username, password, _client_ip(), _user_agent())
    issued = create_session(user.id, _client_ip(), _user_agent())
    active_division = resolve_active_division(user)

    response = jsonify(
        {
            "access_token": create_access_token(user, issued.session.id),
            "token_type": "Bearer",
            "expires_in": current_app.config["JWT_ACCESS_TOKEN_EXPIRES"],
            "user": _serialize_user(user),
            "divisions": _serialize_divisions(user),
            "active_division_id": str(active_division.id) if active_division else None,
            "active_division_code": active_division.code if active_division else None,
            "must_change_password": user.must_change_password,
        }
    )

    _set_refresh_cookie(response, issued.token)

    return response


@auth_bp.route("/refresh", methods=["POST"])
def refresh():
    issued = validate_session(_refresh_token_from_cookie(), _client_ip(), _user_agent())
    user = db.session.get(AppUser, issued.session.user_id)

    if user is None:
        raise AuthError("AUTH_SESSION_EXPIRED", "Session not found..", 401)

    if user.status != "ACTIVE":
        raise AuthError("AUTH_ACCOUNT_INACTIVE", "Your account is inactive.", 403)

    response = jsonify(
        {
            "access_token": create_access_token(user, issued.session.id),
            "token_type": "Bearer",
            "expires_in": current_app.config["JWT_ACCESS_TOKEN_EXPIRES"],
        }
    )

    _set_refresh_cookie(response, issued.token)

    return response


@auth_bp.route("/switch-division", methods=["POST"])
@require_auth
def switch_division():
    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        raise ApiError("AUTH_BAD_REQUEST", "The body must be in JSON format.", 400)

    try:
        division_id = uuid.UUID(str(payload.get("division_id")))
    except (TypeError, ValueError):
        raise ApiError("AUTH_BAD_REQUEST", "A valid division is required.", 400)

    user = g.current_user
    membership = next(
        (item for item in user.division_memberships if item.division_id == division_id),
        None,
    )

    if membership is None or not membership.division.is_active:
        raise AuthError("DIVISION_FORBIDDEN", "You do not have access to this division.", 403)

    user.last_division_id = division_id
    db.session.commit()

    active_division = membership.division
    session_id = uuid.UUID(g.token_claims["sid"])

    response = jsonify(
        {
            "access_token": create_access_token(user, session_id),
            "token_type": "Bearer",
            "expires_in": current_app.config["JWT_ACCESS_TOKEN_EXPIRES"],
            "active_division_id": str(active_division.id),
            "active_division_code": active_division.code,
        }
    )
    response.headers["Cache-Control"] = "no-store"

    return response


@auth_bp.route("/logout", methods=["POST"])
def logout():
    revoke_session(_refresh_token_from_cookie(), _client_ip(), _user_agent())

    response = current_app.make_response(("", 204))
    _clear_refresh_cookie(response)

    return response


@auth_bp.route("/me", methods=["GET"])
@require_auth
def me():
    user = g.current_user
    active_division = _find_division(user, g.token_claims.get("div"))

    return jsonify(
        {
            "user": _serialize_user(user),
            "divisions": _serialize_divisions(user),
            "active_division_id": str(active_division.id) if active_division else None,
            "active_division_code": active_division.code if active_division else None,
            "permissions": g.token_claims.get("perms", []),
            "must_change_password": user.must_change_password,
        }
    )


@auth_bp.route("/password", methods=["POST"])
@require_auth
def change_password():
    payload = request.get_json(silent=True) or {}
    current_password = payload.get("current_password")
    new_password = payload.get("new_password")

    if not current_password or not new_password:
        raise ApiError("AUTH_BAD_REQUEST", "Current password and new password are required.", 400)

    user = g.current_user
    valid, err_msg = check_password_policy(new_password, user.username, user.email)
    if not valid:
        raise ApiError("PASSWORD_POLICY", err_msg, 422)

    if not verify_password(user.password_hash, current_password):
        raise AuthError("AUTH_INVALID_CREDENTIALS", "Current password is incorrect.", 401)

    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.token_version += 1
    db.session.commit()

    return jsonify({"message": "Password updated successfully."}), 200


@auth_bp.route("/logout-all", methods=["POST"])
@require_auth
def logout_all():
    user = g.current_user
    AuthSession.query.filter_by(user_id=user.id, revoked_at=None).update(
        {"revoked_at": utcnow(), "revoked_reason": "LOGOUT_ALL"}
    )
    user.token_version += 1
    db.session.commit()

    response = jsonify({"message": "Berhasil logout dari semua perangkat."})
    _clear_refresh_cookie(response)
    return response, 200


@auth_bp.route("/invite/<string:token>", methods=["GET"])
def get_invite_info(token):
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    tok = PasswordToken.query.filter_by(token_hash=token_hash).first()
    if not tok:
        raise ApiError("TOKEN_NOT_FOUND", "Link aktivasi atau reset password tidak valid.", 404)
    if tok.used_at is not None:
        raise ApiError("TOKEN_USED", "Link aktivasi atau reset password ini sudah pernah digunakan.", 410)
    if tok.expires_at < utcnow():
        raise ApiError("TOKEN_EXPIRED", "Link aktivasi atau reset password sudah kedaluwarsa.", 410)

    user = db.session.get(AppUser, tok.user_id)
    if not user:
        raise ApiError("USER_NOT_FOUND", "Pengguna tidak ditemukan.", 404)

    return jsonify({
        "kind": tok.kind,
        "email": user.email,
        "full_name": user.full_name,
        "username": user.username,
    }), 200


@auth_bp.route("/invite/accept", methods=["POST"])
def accept_invite():
    payload = request.get_json(silent=True) or {}
    token = payload.get("token")
    password = payload.get("password")

    if not token or not password:
        raise ApiError("AUTH_BAD_REQUEST", "Token dan password wajib diisi.", 400)

    token_hash = hashlib.sha256(str(token).encode()).hexdigest()
    tok = PasswordToken.query.filter_by(token_hash=token_hash).first()
    if not tok:
        raise ApiError("TOKEN_NOT_FOUND", "Link aktivasi atau reset password tidak valid.", 404)
    if tok.used_at is not None:
        raise ApiError("TOKEN_USED", "Link aktivasi atau reset password ini sudah pernah digunakan.", 410)
    if tok.expires_at < utcnow():
        raise ApiError("TOKEN_EXPIRED", "Link aktivasi atau reset password sudah kedaluwarsa.", 410)

    user = db.session.get(AppUser, tok.user_id)
    if not user:
        raise ApiError("USER_NOT_FOUND", "Pengguna tidak ditemukan.", 404)

    valid, msg = check_password_policy(password, user.username, user.email)
    if not valid:
        raise ApiError("PASSWORD_POLICY", msg, 422)

    user.password_hash = hash_password(password)
    user.status = "ACTIVE"
    user.must_change_password = False
    user.token_version += 1
    tok.used_at = utcnow()

    # Invalidate other pending tokens for this user
    PasswordToken.query.filter(
        PasswordToken.user_id == user.id,
        PasswordToken.id != tok.id,
        PasswordToken.used_at.is_(None),
    ).update({"used_at": utcnow()})

    # Revoke old sessions if this was a reset
    if tok.kind == "RESET":
        AuthSession.query.filter_by(user_id=user.id, revoked_at=None).update(
            {"revoked_at": utcnow(), "revoked_reason": "PASSWORD_RESET_COMPLETED"}
        )

    db.session.commit()

    issued = create_session(user.id, _client_ip(), _user_agent())
    active_division = resolve_active_division(user)

    response = jsonify(
        {
            "message": "Akun berhasil diaktifkan." if tok.kind == "INVITE" else "Password berhasil diperbarui.",
            "access_token": create_access_token(user, issued.session.id),
            "token_type": "Bearer",
            "expires_in": current_app.config["JWT_ACCESS_TOKEN_EXPIRES"],
            "user": _serialize_user(user),
            "divisions": _serialize_divisions(user),
            "active_division_id": str(active_division.id) if active_division else None,
            "active_division_code": active_division.code if active_division else None,
            "must_change_password": user.must_change_password,
        }
    )
    _set_refresh_cookie(response, issued.token)
    return response, 200


@auth_bp.route("/sessions", methods=["GET"])
@require_auth
def list_sessions():
    user = g.current_user
    # Admin can view all platform sessions if requested
    query = AuthSession.query
    if not user.is_admin or request.args.get("scope") != "platform":
        query = query.filter_by(user_id=user.id)

    sessions = query.order_by(AuthSession.created_at.desc()).limit(100).all()
    user_map = {u.id: (u.full_name or u.username) for u in AppUser.query.all()}

    return jsonify(
        {
            "data": [
                {
                    "id": str(s.id),
                    "user_id": str(s.user_id),
                    "user_name": user_map.get(s.user_id, "-"),
                    "ip": s.ip or "-",
                    "user_agent": s.user_agent or "-",
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                    "last_used_at": s.last_used_at.isoformat() if s.last_used_at else None,
                    "is_active": s.revoked_at is None and s.expires_at > utcnow(),
                    "revoked_at": s.revoked_at.isoformat() if s.revoked_at else None,
                }
                for s in sessions
            ]
        }
    ), 200


@auth_bp.route("/sessions/<uuid:session_id>", methods=["DELETE"])
@require_auth
def revoke_session_by_id(session_id):
    user = g.current_user
    sess = db.session.get(AuthSession, session_id)
    if not sess:
        raise ApiError("NOT_FOUND", "Session not found.", 404)

    if not user.is_admin and sess.user_id != user.id:
        raise AuthError("FORBIDDEN", "Cannot revoke session belonging to another user.", 403)

    sess.revoked_at = utcnow()
    sess.revoked_reason = "MANUAL_REVOCATION"
    db.session.commit()

    return "", 204

