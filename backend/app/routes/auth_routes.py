import uuid

from flask import Blueprint, Response, current_app, g, jsonify, request

from app import db
from app.core.errors import ApiError, AuthError
from app.core.security import require_auth
from app.models.user import AppUser, Division
from app.services.auth_service import (
    authenticate_user,
    create_access_token,
    resolve_active_division,
)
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
