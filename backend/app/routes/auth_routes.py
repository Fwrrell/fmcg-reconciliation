from flask import Blueprint, Response, current_app, jsonify, request

from app.core.errors import ApiError
from app.models.user import AppUser
from app.services.auth_service import (
    authenticate_user,
    generate_access_token,
    resolve_active_division,
)
from app.services.session_service import create_session

# register_blueprint(url_prefix=...) would replace this prefix instead of
# adding to it, so the full path is defined here.
auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

USERNAME_MAX_LENGTH = 120
PASSWORD_MAX_LENGTH = 128


def _read_credentials() -> tuple[str, str]:
    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        raise ApiError("AUTH_BAD_REQUEST", "Body harus berupa JSON.", 400)

    username = payload.get("username")
    password = payload.get("password")

    if not isinstance(username, str) or not isinstance(password, str):
        raise ApiError("AUTH_BAD_REQUEST", "Username dan password wajib diisi.", 400)

    username = username.strip()

    if not username or not password:
        raise ApiError("AUTH_BAD_REQUEST", "Username dan password wajib diisi.", 400)

    if len(username) > USERNAME_MAX_LENGTH or len(password) > PASSWORD_MAX_LENGTH:
        raise ApiError("AUTH_BAD_REQUEST", "Username atau password terlalu panjang.", 400)

    return username, password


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


@auth_bp.route("/login", methods=["POST"])
def login():
    username, password = _read_credentials()

    ip = request.remote_addr or ""
    user_agent = request.headers.get("User-Agent", "")

    user = authenticate_user(username, password, ip, user_agent)
    issued = create_session(user.id, ip, user_agent)
    active_division = resolve_active_division(user)

    access_token = generate_access_token(
        user,
        session_id=issued.session.id,
        division_code=active_division.code if active_division else None,
        permissions=[],  # TODO: fill from role permissions
    )

    response = jsonify(
        {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": current_app.config["JWT_ACCESS_TOKEN_EXPIRES"],
            "user": {
                "id": str(user.id),
                "username": user.username,
                "full_name": user.full_name,
                "status": user.status,
            },
            "divisions": _serialize_divisions(user),
            "active_division_id": str(active_division.id) if active_division else None,
            "active_division_code": active_division.code if active_division else None,
            "must_change_password": user.must_change_password,
        }
    )

    _set_refresh_cookie(response, issued.token)

    return response
