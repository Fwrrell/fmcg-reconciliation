import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from flask import Blueprint, g, jsonify, request
from sqlalchemy import func, or_
from werkzeug.exceptions import BadRequest, Conflict, Forbidden, NotFound

from app import db
from app.core.errors import ApiError
from app.core.security import (
    assert_division_access,
    require_auth,
    require_permission,
    require_platform_admin,
)
from app.models.audit import PromoAudit
from app.models.user import (
    AppUser,
    AuthEvent,
    AuthSession,
    Division,
    PasswordToken,
    UserDivision,
    utcnow,
)
from app.services.password_service import check_password_policy, hash_password
from app.services.setting_service import (
    create_pph_rate,
    delete_pph_rate,
    get_allowed_ppn_types,
    get_division_ppn_override,
    get_effective_ppn_rate,
    get_global_ppn_rate,
    list_pph_rates,
    serialize_pph_rate,
    set_division_ppn_override,
    set_global_ppn_rate,
    update_pph_rate,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")
divisions_bp = Blueprint("divisions", __name__, url_prefix="/api/divisions")
tax_bp = Blueprint("tax", __name__, url_prefix="/api/tax")


def _serialize_user_admin(user: AppUser) -> dict:
    divisions = []
    for m in sorted(
        user.division_memberships,
        key=lambda x: x.division.sort_order if x.division else 0,
    ):
        if m.division:
            divisions.append(
                {
                    "id": str(m.division.id),
                    "code": m.division.code,
                    "label": m.division.label,
                    "principal": m.division.principal,
                    "role": m.role,
                }
            )

    return {
        "id": str(user.id),
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name or user.username,
        "status": user.status,
        "is_admin": user.is_admin,
        "must_change_password": user.must_change_password,
        "failed_login_count": user.failed_login_count,
        "locked_until": user.locked_until.isoformat() if user.locked_until else None,
        "last_division_id": str(user.last_division_id)
        if user.last_division_id
        else None,
        "created_at": user.created_at.isoformat()
        if hasattr(user, "created_at") and user.created_at
        else None,
        "divisions": divisions,
    }


@admin_bp.route("/users", methods=["GET"])
@require_auth
@require_permission("team.read")
def list_users():
    division_id_str = request.args.get("division_id")
    status_filter = request.args.get("status")
    keyword = (request.args.get("q") or "").strip().lower()
    page = max(int(request.args.get("page", 1)), 1)
    size = min(max(int(request.args.get("size", 25)), 1), 100)

    query = AppUser.query

    # Division scope filter
    if division_id_str:
        try:
            div_uuid = uuid.UUID(division_id_str)
            query = query.join(UserDivision, UserDivision.user_id == AppUser.id).filter(
                UserDivision.division_id == div_uuid
            )
        except ValueError:
            raise BadRequest("Format division_id tidak valid.")
    elif not g.user.is_admin:
        # Regular division supervisors only see users in their assigned divisions
        user_div_ids = [m.division_id for m in g.user.division_memberships]
        query = (
            query.join(UserDivision, UserDivision.user_id == AppUser.id)
            .filter(UserDivision.division_id.in_(user_div_ids))
            .distinct()
        )

    if status_filter:
        query = query.filter(AppUser.status == status_filter)

    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            or_(
                func.lower(AppUser.username).ilike(like),
                func.lower(AppUser.email).ilike(like),
                func.lower(AppUser.full_name).ilike(like),
            )
        )

    total = query.count()
    users = (
        query.order_by(AppUser.username.asc())
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )

    return jsonify(
        {
            "data": [_serialize_user_admin(u) for u in users],
            "meta": {
                "page": page,
                "size": size,
                "total": total,
            },
        }
    ), 200


@admin_bp.route("/users", methods=["POST"])
@require_auth
@require_permission("team.write")
def create_user():
    payload = request.get_json() or {}
    email = (payload.get("email") or "").strip().lower()
    full_name = (payload.get("full_name") or "").strip()
    username = (payload.get("username") or "").strip().lower()
    if not username and email:
        username = email.split("@")[0]
    is_admin = bool(payload.get("is_admin", False))
    role_input = (payload.get("role") or "").strip().upper()
    if role_input == "SUPERADMIN":
        is_admin = True

    if not email:
        raise BadRequest("Email wajib diisi.")
    if not full_name:
        raise BadRequest("Nama lengkap wajib diisi.")
    if not username:
        raise BadRequest("Username wajib diisi.")

    # Platform admin role can only be assigned by an existing platform admin
    if is_admin and not g.user.is_admin:
        raise Forbidden("Hanya platform superadmin yang dapat membuat user admin.")

    # Check uniqueness
    existing_user = AppUser.query.filter(
        or_(
            func.lower(AppUser.username) == username, func.lower(AppUser.email) == email
        )
    ).first()
    if existing_user:
        raise Conflict("Username atau email sudah terdaftar.")

    # Invitation flow: user status INVITED, password_hash is NULL until accepted
    new_user = AppUser(
        username=username,
        email=email,
        full_name=full_name,
        password_hash=None,
        status="INVITED",
        is_admin=is_admin,
        must_change_password=False,
    )
    db.session.add(new_user)
    db.session.flush()

    # Generate 72-hour one-time activation token
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    expires_at = utcnow() + timedelta(hours=72)

    token_record = PasswordToken(
        user_id=new_user.id,
        kind="INVITE",
        token_hash=token_hash,
        expires_at=expires_at,
        created_by=g.user.id,
    )
    db.session.add(token_record)

    # Assign initial division(s)
    division_id_str = payload.get("division_id")
    role = payload.get("role") or ("SUPERADMIN" if is_admin else "STAFF")

    if division_id_str:
        try:
            div_id = uuid.UUID(division_id_str)
            db.session.add(
                UserDivision(
                    user_id=new_user.id,
                    division_id=div_id,
                    role=role,
                    granted_by=g.user.id,
                )
            )
            new_user.last_division_id = div_id
        except ValueError:
            pass

    # Support multiple divisions array: [{"division_id": "...", "role": "..."}]
    divisions_payload = payload.get("divisions") or []
    for item in divisions_payload:
        div_uuid_str = item.get("division_id")
        div_role = item.get("role", "FINANCE_STAFF")
        if div_uuid_str:
            try:
                div_id = uuid.UUID(div_uuid_str)
                # Avoid duplicate assignment
                if not UserDivision.query.filter_by(
                    user_id=new_user.id, division_id=div_id
                ).first():
                    db.session.add(
                        UserDivision(
                            user_id=new_user.id,
                            division_id=div_id,
                            role=div_role,
                            granted_by=g.user.id,
                        )
                    )
            except ValueError:
                pass

    # Jika Superadmin dibuat tanpa divisi eksplisit, assign ke semua divisi aktif
    if is_admin and not division_id_str and not divisions_payload:
        all_divs = Division.query.filter_by(is_active=True).all()
        for d in all_divs:
            db.session.add(
                UserDivision(
                    user_id=new_user.id,
                    division_id=d.id,
                    role="ADMIN",
                    granted_by=g.user.id,
                )
            )
        if all_divs:
            new_user.last_division_id = all_divs[0].id

    # Record audit event
    db.session.add(
        AuthEvent(
            user_id=g.user.id,
            event_type="USER_INVITED",
            outcome="SUCCESS",
            ip=request.remote_addr or "",
            user_agent=request.headers.get("User-Agent", ""),
            detail={"created_username": username, "target_user_id": str(new_user.id)},
        )
    )

    db.session.commit()

    return jsonify(
        {
            "message": "Undangan pengguna berhasil dibuat.",
            "invite_token": raw_token,
            "invite_url": f"/aktivasi?token={raw_token}",
            "data": _serialize_user_admin(new_user),
        }
    ), 201


def assert_can_manage_user(actor: AppUser, target: AppUser) -> None:
    if getattr(actor, "is_admin", False):
        return
    if getattr(target, "is_admin", False):
        raise Forbidden("Hanya Superadmin yang dapat mengelola akun Superadmin.")
    actor_admin_divs = {m.division_id for m in actor.division_memberships if m.role in ("ADMIN", "DIVISION_ADMIN")}
    target_divs = {m.division_id for m in target.division_memberships}
    if not (actor_admin_divs & target_divs):
        raise Forbidden("Anda tidak memiliki izin untuk mengelola pengguna dari divisi lain.")


@admin_bp.route("/users/<uuid:user_id>", methods=["GET"])
@require_auth
@require_permission("team.read")
def get_user_detail(user_id):
    user = db.session.get(AppUser, user_id)
    if not user:
        raise NotFound("Pengguna tidak ditemukan.")

    assert_can_manage_user(g.user, user)

    return jsonify({"data": _serialize_user_admin(user)}), 200


@admin_bp.route("/users/<uuid:user_id>", methods=["PATCH"])
@require_auth
@require_permission("team.write")
def update_user(user_id):
    user = db.session.get(AppUser, user_id)
    if not user:
        raise NotFound("Pengguna tidak ditemukan.")

    assert_can_manage_user(g.user, user)

    payload = request.get_json() or {}

    if "full_name" in payload:
        user.full_name = payload["full_name"].strip()
    if "email" in payload:
        user.email = payload["email"].strip().lower()
    if "status" in payload:
        new_status = payload["status"]
        old_status = user.status
        user.status = new_status
        # If suspended or locked, invalidate tokens and revoke all active sessions immediately
        if new_status in ("SUSPENDED", "LOCKED") or (
            old_status != new_status and new_status != "ACTIVE"
        ):
            user.token_version += 1
            AuthSession.query.filter_by(user_id=user.id, revoked_at=None).update(
                {
                    "revoked_at": utcnow(),
                    "revoked_reason": f"STATUS_CHANGED_TO_{new_status}",
                }
            )
    if "is_admin" in payload and g.user.is_admin:
        user.is_admin = bool(payload["is_admin"])

    # Password reset by admin (uses policy check)
    new_password = payload.get("password")
    if new_password:
        if user.is_admin:
            raise Forbidden("Kata sandi akun Superadmin (owner/developer) tidak dapat diubah oleh admin.")
        valid, msg = check_password_policy(new_password, user.username, user.email)
        if not valid:
            raise BadRequest(msg)
        user.password_hash = hash_password(new_password)
        user.must_change_password = True
        user.token_version += 1
        AuthSession.query.filter_by(user_id=user.id, revoked_at=None).update(
            {"revoked_at": utcnow(), "revoked_reason": "PASSWORD_RESET_BY_ADMIN"}
        )

    # Update division memberships if provided
    if "divisions" in payload and isinstance(payload["divisions"], list):
        # Do not wipe divisions if target is superadmin and list is empty
        if not (user.is_admin and len(payload["divisions"]) == 0):
            UserDivision.query.filter_by(user_id=user.id).delete()
            for item in payload["divisions"]:
                try:
                    div_id = uuid.UUID(item.get("division_id"))
                    div_role = item.get("role", "STAFF")
                    db.session.add(
                        UserDivision(
                            user_id=user.id,
                            division_id=div_id,
                            role=div_role,
                            granted_by=g.user.id,
                        )
                    )
                except (ValueError, TypeError):
                    continue

    db.session.commit()

    return jsonify(
        {
            "message": "Pengguna berhasil diperbarui.",
            "data": _serialize_user_admin(user),
        }
    ), 200


@admin_bp.route("/users/<uuid:user_id>/unlock", methods=["POST"])
@require_auth
@require_permission("team.write")
def unlock_user(user_id):
    user = db.session.get(AppUser, user_id)
    if not user:
        raise NotFound("Pengguna tidak ditemukan.")

    assert_can_manage_user(g.user, user)

    if user.status == "SUSPENDED":
        raise BadRequest("Akun dalam status SUSPENDED. Silakan aktifkan kembali melalui edit pengguna.")

    user.status = "ACTIVE"
    user.failed_login_count = 0
    user.locked_until = None
    db.session.commit()

    return jsonify({"message": f"Akun {user.username} berhasil dibuka."}), 200


@admin_bp.route("/users/<uuid:user_id>/reset-password", methods=["POST"])
@require_auth
@require_permission("team.write")
def reset_user_password(user_id):
    user = db.session.get(AppUser, user_id)
    if not user:
        raise NotFound("Pengguna tidak ditemukan.")

    assert_can_manage_user(g.user, user)

    if user.status == "SUSPENDED":
        raise BadRequest("Tidak dapat membuat tautan reset kata sandi untuk akun SUSPENDED.")

    if user.is_admin:
        raise Forbidden("Kata sandi akun Superadmin (owner/developer) tidak dapat di-reset oleh admin.")

    user.token_version += 1
    AuthSession.query.filter_by(user_id=user.id, revoked_at=None).update(
        {"revoked_at": utcnow(), "revoked_reason": "PASSWORD_RESET_REQUESTED"}
    )

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    expires_at = utcnow() + timedelta(minutes=30)

    token_record = PasswordToken(
        user_id=user.id,
        kind="RESET",
        token_hash=token_hash,
        expires_at=expires_at,
        created_by=g.user.id,
    )
    db.session.add(token_record)

    db.session.add(
        AuthEvent(
            user_id=g.user.id,
            event_type="PASSWORD_RESET_LINK_GENERATED",
            outcome="SUCCESS",
            ip=request.remote_addr or "",
            user_agent=request.headers.get("User-Agent", ""),
            detail={"target_username": user.username, "target_user_id": str(user.id)},
        )
    )

    db.session.commit()

    return jsonify(
        {
            "message": "Link reset password berhasil dibuat.",
            "reset_token": raw_token,
            "reset_url": f"/aktivasi?token={raw_token}",
        }
    ), 200


# ============================================================================
# Audit Logs Endpoints
# ============================================================================


@admin_bp.route("/audit-events", methods=["GET"])
@require_auth
@require_permission("audit.read")
def list_audit_events():
    page = max(int(request.args.get("page", 1)), 1)
    size = min(max(int(request.args.get("size", 25)), 1), 100)
    event_type = request.args.get("event_type")

    query = AuthEvent.query
    if event_type:
        query = query.filter(AuthEvent.event_type == event_type)

    total = query.count()
    events = (
        query.order_by(AuthEvent.ts.desc()).offset((page - 1) * size).limit(size).all()
    )

    user_map = {u.id: (u.full_name or u.username) for u in AppUser.query.all()}

    data = [
        {
            "id": e.id,
            "ts": e.ts.isoformat() if e.ts else None,
            "event_type": e.event_type,
            "outcome": e.outcome,
            "actor": user_map.get(e.user_id, e.username_attempted or "-"),
            "ip": e.ip or "-",
            "user_agent": e.user_agent or "-",
            "detail": e.detail or {},
        }
        for e in events
    ]

    return jsonify(
        {
            "data": data,
            "meta": {
                "page": page,
                "size": size,
                "total": total,
            },
        }
    ), 200


@admin_bp.route("/audit-events/promo", methods=["GET"])
@require_auth
@require_permission("audit.read")
def list_promo_audit_events():
    page = max(int(request.args.get("page", 1)), 1)
    size = min(max(int(request.args.get("size", 25)), 1), 100)
    entity = request.args.get("entity")
    action = request.args.get("action")
    division_id_str = request.args.get("division_id")

    query = PromoAudit.query
    if entity:
        query = query.filter(PromoAudit.entity == entity)
    if action:
        query = query.filter(PromoAudit.action == action)
    if division_id_str:
        try:
            div_id = uuid.UUID(division_id_str)
            query = query.filter(PromoAudit.division_id == div_id)
        except ValueError:
            pass
    elif not g.user.is_admin and g.user.last_division_id:
        query = query.filter(PromoAudit.division_id == g.user.last_division_id)

    total = query.count()
    events = (
        query.order_by(PromoAudit.ts.desc())
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )

    user_map = {u.id: (u.full_name or u.username) for u in AppUser.query.all()}
    div_map = {d.id: d.code for d in Division.query.all()}

    data = [
        {
            "id": e.id,
            "ts": e.ts.isoformat() if e.ts else None,
            "entity": e.entity,
            "entity_id": str(e.entity_id),
            "action": e.action,
            "field": e.field,
            "old_value": e.old_value,
            "new_value": e.new_value,
            "actor": user_map.get(e.actor_id, "-") if e.actor_id else "-",
            "division": div_map.get(e.division_id, "-") if e.division_id else "-",
            "detail": e.detail or {},
        }
        for e in events
    ]

    return jsonify(
        {
            "data": data,
            "meta": {
                "page": page,
                "size": size,
                "total": total,
                "total_pages": (total + size - 1) // size if total > 0 else 1,
            },
        }
    ), 200


# ============================================================================
# Global Divisions Endpoints
# ============================================================================


def _serialize_division(d: Division, global_ppn: float | None = None) -> dict:
    if global_ppn is None:
        global_ppn = float(get_global_ppn_rate())
    override = get_division_ppn_override(d.id)
    override_val = float(override) if override is not None else None
    effective_val = override_val if override_val is not None else global_ppn
    return {
        "id": str(d.id),
        "code": d.code,
        "label": d.label,
        "principal": d.principal,
        "sort_order": d.sort_order,
        "is_active": d.is_active,
        "ppn_rate_override": override_val,
        "effective_ppn_rate": effective_val,
    }


@divisions_bp.route("", methods=["GET"])
@require_auth
def list_all_divisions():
    divisions = Division.query.order_by(Division.sort_order.asc()).all()
    global_ppn = float(get_global_ppn_rate())
    return jsonify(
        {"data": [_serialize_division(d, global_ppn=global_ppn) for d in divisions]}
    ), 200


@divisions_bp.route("", methods=["POST"])
@require_auth
@require_platform_admin
def create_division():
    payload = request.get_json() or {}
    code = (payload.get("code") or "").strip().upper()
    label = (payload.get("label") or "").strip()
    principal = (payload.get("principal") or "").strip()

    try:
        sort_order = int(payload.get("sort_order", 99))
    except (ValueError, TypeError):
        sort_order = 99

    is_active_val = payload.get("is_active")
    if is_active_val is None:
        is_active = True
    elif isinstance(is_active_val, str):
        is_active = is_active_val.lower() not in ("false", "0", "no")
    else:
        is_active = bool(is_active_val)

    if not code or not label:
        raise BadRequest("Kode dan label divisi wajib diisi.")

    if Division.query.filter_by(code=code).first():
        raise Conflict(f"Divisi dengan kode {code} sudah ada.")

    div = Division(
        code=code,
        label=label,
        principal=principal or code,
        sort_order=sort_order,
        is_active=is_active,
    )
    db.session.add(div)
    db.session.commit()

    return jsonify(
        {
            "message": "Divisi berhasil dibuat.",
            "data": _serialize_division(div),
        }
    ), 201


@divisions_bp.route("/<uuid:division_id>", methods=["GET"])
@require_auth
def get_division(division_id):
    division = db.session.get(Division, division_id)
    if not division:
        raise NotFound("Divisi tidak ditemukan.")
    return jsonify({"data": _serialize_division(division)}), 200


@divisions_bp.route("/<uuid:division_id>", methods=["PATCH"])
@require_auth
@require_platform_admin
def update_division(division_id):
    division = db.session.get(Division, division_id)
    if not division:
        raise NotFound("Divisi tidak ditemukan.")

    payload = request.get_json() or {}
    if "label" in payload:
        division.label = payload["label"].strip()
    if "principal" in payload:
        division.principal = payload["principal"].strip()
    if "sort_order" in payload:
        division.sort_order = int(payload["sort_order"])
    if "is_active" in payload:
        division.is_active = bool(payload["is_active"])
    if "ppn_rate_override" in payload:
        set_division_ppn_override(
            division_id, payload.get("ppn_rate_override"), user_id=g.user.id
        )

    db.session.commit()

    return jsonify(
        {
            "message": "Divisi berhasil diperbarui.",
            "data": _serialize_division(division),
        }
    ), 200


# ============================================================================
# Tax Settings & PPh Master Endpoints
# ============================================================================


@admin_bp.route("/tax-settings", methods=["GET"])
@require_auth
@require_platform_admin
def get_admin_tax_settings():
    global_ppn = float(get_global_ppn_rate())
    divisions = Division.query.order_by(Division.sort_order.asc()).all()
    return jsonify(
        {
            "data": {
                "global_ppn_rate": global_ppn,
                "divisions": [
                    _serialize_division(d, global_ppn=global_ppn) for d in divisions
                ],
            }
        }
    ), 200


@admin_bp.route("/tax-settings/global", methods=["PATCH"])
@require_auth
@require_platform_admin
def update_global_tax_settings():
    payload = request.get_json() or {}
    if "ppn_rate_default" not in payload:
        raise BadRequest("ppn_rate_default wajib diisi.")

    old_rate = float(get_global_ppn_rate())
    new_rate = set_global_ppn_rate(payload.get("ppn_rate_default"), user_id=g.user.id)
    db.session.add(
        AuthEvent(
            user_id=g.user.id,
            event_type="TAX_GLOBAL_PPN_UPDATED",
            outcome="SUCCESS",
            ip=request.remote_addr or "",
            user_agent=request.headers.get("User-Agent", ""),
            detail={"old_rate": old_rate, "new_rate": float(new_rate)},
        )
    )
    db.session.commit()
    return jsonify(
        {
            "message": "Tarif PPN global berhasil diperbarui.",
            "data": {"global_ppn_rate": float(new_rate)},
        }
    ), 200


@admin_bp.route("/tax-settings/divisions/<uuid:division_id>", methods=["PATCH"])
@require_auth
@require_platform_admin
def update_division_tax_settings(division_id):
    payload = request.get_json() or {}
    if "ppn_rate_override" not in payload:
        raise BadRequest("ppn_rate_override wajib disertakan (angka atau null).")

    old_override = get_division_ppn_override(division_id)
    new_override = set_division_ppn_override(
        division_id, payload.get("ppn_rate_override"), user_id=g.user.id
    )
    effective = get_effective_ppn_rate(division_id)
    db.session.add(
        AuthEvent(
            user_id=g.user.id,
            event_type="TAX_DIVISION_PPN_UPDATED",
            outcome="SUCCESS",
            ip=request.remote_addr or "",
            user_agent=request.headers.get("User-Agent", ""),
            detail={
                "division_id": str(division_id),
                "old_override": float(old_override) if old_override is not None else None,
                "new_override": float(new_override) if new_override is not None else None,
                "effective_ppn_rate": float(effective),
            },
        )
    )
    db.session.commit()
    return jsonify(
        {
            "message": "Pengaturan PPN divisi berhasil diperbarui.",
            "data": {
                "division_id": str(division_id),
                "ppn_rate_override": float(new_override) if new_override is not None else None,
                "effective_ppn_rate": float(effective),
            },
        }
    ), 200


@admin_bp.route("/pph-rates", methods=["GET"])
@require_auth
@require_platform_admin
def admin_list_pph_rates():
    items = list_pph_rates(include_inactive=True)
    return jsonify({"data": [serialize_pph_rate(item) for item in items]}), 200


@admin_bp.route("/pph-rates", methods=["POST"])
@require_auth
@require_platform_admin
def admin_create_pph_rate():
    payload = request.get_json() or {}
    item = create_pph_rate(payload, user_id=g.user.id)
    return jsonify(
        {
            "message": "Tarif PPh berhasil ditambahkan.",
            "data": serialize_pph_rate(item),
        }
    ), 201


@admin_bp.route("/pph-rates/<uuid:rate_id>", methods=["PATCH"])
@require_auth
@require_platform_admin
def admin_update_pph_rate(rate_id):
    payload = request.get_json() or {}
    item = update_pph_rate(rate_id, payload)
    return jsonify(
        {
            "message": "Tarif PPh berhasil diperbarui.",
            "data": serialize_pph_rate(item),
        }
    ), 200


@admin_bp.route("/pph-rates/<uuid:rate_id>", methods=["DELETE"])
@require_auth
@require_platform_admin
def admin_delete_pph_rate(rate_id):
    delete_pph_rate(rate_id)
    return jsonify({"message": "Tarif PPh berhasil dihapus."}), 200


@tax_bp.route("/options", methods=["GET"])
@require_auth
def get_tax_options():
    """Read-only active tax configuration for transaction forms."""
    div_str = request.args.get("division_id") or request.headers.get("X-Division-Id")
    division_id = None
    if div_str:
        try:
            division_id = uuid.UUID(div_str)
        except ValueError:
            raise BadRequest("Format division_id tidak valid.")
        assert_division_access(g.user, division_id)
    elif g.user.last_division_id:
        division_id = g.user.last_division_id

    global_ppn = float(get_global_ppn_rate())
    override = get_division_ppn_override(division_id)
    effective = float(get_effective_ppn_rate(division_id))
    active_pph = list_pph_rates(include_inactive=False)
    ppn_types = get_allowed_ppn_types(division_id)

    return jsonify(
        {
            "data": {
                "global_ppn_rate": global_ppn,
                "ppn_rate_override": float(override) if override is not None else None,
                "effective_ppn_rate": effective,
                "ppn_types": ppn_types,
                "pph_rates": [serialize_pph_rate(item) for item in active_pph],
            }
        }
    ), 200
