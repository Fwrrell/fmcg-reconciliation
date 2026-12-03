import uuid

from flask import Blueprint, g, jsonify, request

from app.core.errors import ApiError
from app.core.security import assert_division_access, require_auth, require_permission
from app.services.credit_note_service import CreditNoteService

cn_bp = Blueprint("cn", __name__, url_prefix="/api/cn")


def _get_division_id(payload: dict | None = None) -> uuid.UUID:
    div_str = request.headers.get("X-Division-Id") or request.args.get("division_id")
    if not div_str and payload:
        div_str = payload.get("division_id")

    if not div_str:
        if getattr(g, "current_user", None) and g.current_user.last_division_id:
            div_id = g.current_user.last_division_id
        else:
            raise ApiError(
                "DIVISION_REQUIRED",
                "Header X-Division-Id atau parameter division_id wajib disertakan.",
                400,
            )
    else:
        try:
            div_id = uuid.UUID(str(div_str))
        except ValueError:
            raise ApiError("VALIDATION_ERROR", "Format division_id tidak valid.", 422)

    assert_division_access(g.current_user, div_id)
    return div_id


def _parse_int_arg(name: str, default: int) -> int:
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        raise ApiError("VALIDATION_ERROR", f"Parameter {name} harus berupa angka.", 422)


@cn_bp.route("", methods=["GET"])
@require_auth
@require_permission("cn.read")
def list_credit_notes():
    division_id = _get_division_id()
    claim_id_str = request.args.get("claim_id")
    claim_id = None
    if claim_id_str:
        try:
            claim_id = uuid.UUID(claim_id_str)
        except ValueError:
            raise ApiError("VALIDATION_ERROR", "Format claim_id tidak valid.", 422)

    page = max(1, _parse_int_arg("page", 1))
    size = min(100, max(1, _parse_int_arg("size", 25)))

    data, meta = CreditNoteService.list_credit_notes(
        division_id=division_id,
        periode_from=request.args.get("periode_from"),
        periode_to=request.args.get("periode_to"),
        status=request.args.get("status"),
        sumber=request.args.get("sumber"),
        claim_id=claim_id,
        q=request.args.get("q"),
        page=page,
        size=size,
    )
    return jsonify({"data": data, "meta": meta}), 200


@cn_bp.route("/search", methods=["GET"])
@require_auth
@require_permission("cn.read")
def search_credit_notes():
    division_id = _get_division_id()
    q = request.args.get("q", "")
    limit = _parse_int_arg("limit", 20)
    for_assign = request.args.get("for_assign", "").strip().lower() == "true"
    data = CreditNoteService.search_credit_notes(
        division_id=division_id, q=q, limit=limit, for_assign=for_assign
    )
    return jsonify({"data": data}), 200


@cn_bp.route("", methods=["POST"])
@require_auth
@require_permission("cn.write")
def create_credit_note():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ApiError("INVALID_JSON", "Payload request harus berformat JSON.", 400)

    division_id = _get_division_id(payload)
    result = CreditNoteService.create_credit_note(
        division_id=division_id,
        data=payload,
        user_id=g.current_user.id,
    )
    return jsonify({"message": "Credit Note berhasil dibuat.", "data": result}), 201


@cn_bp.route("/<uuid:cn_id>", methods=["GET"])
@require_auth
@require_permission("cn.read")
def get_credit_note(cn_id):
    division_id = _get_division_id()
    detail = CreditNoteService.get_credit_note_detail(cn_id, division_id)
    return jsonify({"data": detail}), 200


@cn_bp.route("/<uuid:cn_id>", methods=["PATCH"])
@require_auth
@require_permission("cn.write")
def update_credit_note(cn_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ApiError("INVALID_JSON", "Payload request harus berformat JSON.", 400)

    division_id = _get_division_id(payload)
    result = CreditNoteService.update_credit_note(
        cn_id=cn_id,
        division_id=division_id,
        data=payload,
        user_id=g.current_user.id,
    )
    return jsonify({"message": "Credit Note berhasil diperbarui.", "data": result}), 200


@cn_bp.route("/<uuid:cn_id>/submit", methods=["POST"])
@require_auth
@require_permission("cn.write")
def submit_credit_note(cn_id):
    division_id = _get_division_id()
    payload = request.get_json(silent=True) or {}
    res = CreditNoteService.submit_credit_note(
        cn_id=cn_id,
        user_id=g.current_user.id,
        division_id=division_id,
        confirm_over_claim=bool(payload.get("confirm_over_claim")),
    )
    return jsonify({"message": "Credit Note berhasil diajukan.", "data": res}), 200


@cn_bp.route("/<uuid:cn_id>/approve", methods=["POST"])
@require_auth
@require_permission("cn.approve")
def approve_credit_note(cn_id):
    division_id = _get_division_id()
    res = CreditNoteService.approve_credit_note(
        cn_id=cn_id, user_id=g.current_user.id, division_id=division_id
    )
    return jsonify({"message": "Credit Note berhasil disetujui.", "data": res}), 200


@cn_bp.route("/<uuid:cn_id>/reject", methods=["POST"])
@require_auth
@require_permission("cn.approve")
def reject_credit_note(cn_id):
    division_id = _get_division_id()
    payload = request.get_json(silent=True) or {}
    reason = payload.get("reason") or payload.get("catatan") or ""
    res = CreditNoteService.reject_credit_note(
        cn_id=cn_id,
        user_id=g.current_user.id,
        reason=reason,
        division_id=division_id,
    )
    return jsonify({"message": "Credit Note ditolak.", "data": res}), 200


@cn_bp.route("/<uuid:cn_id>/alokasi", methods=["POST"])
@require_auth
@require_permission("cn.write")
def add_alokasi(cn_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ApiError("INVALID_JSON", "Payload request harus berformat JSON.", 400)

    division_id = _get_division_id(payload)
    res = CreditNoteService.add_alokasi(
        cn_id=cn_id,
        division_id=division_id,
        data=payload,
        user_id=g.current_user.id,
    )
    return jsonify({"message": "Alokasi CN berhasil ditambahkan.", "data": res}), 201


@cn_bp.route("/<uuid:cn_id>/alokasi/<uuid:alokasi_id>", methods=["PATCH"])
@require_auth
@require_permission("cn.write")
def update_alokasi(cn_id, alokasi_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ApiError("INVALID_JSON", "Payload request harus berformat JSON.", 400)

    division_id = _get_division_id(payload)
    res = CreditNoteService.update_alokasi(
        cn_id=cn_id,
        alokasi_id=alokasi_id,
        division_id=division_id,
        data=payload,
        user_id=g.current_user.id,
    )
    return jsonify({"message": "Alokasi CN berhasil diperbarui.", "data": res}), 200


@cn_bp.route("/<uuid:cn_id>/alokasi/<uuid:alokasi_id>", methods=["DELETE"])
@require_auth
@require_permission("cn.write")
def remove_alokasi(cn_id, alokasi_id):
    division_id = _get_division_id()
    res = CreditNoteService.remove_alokasi(
        cn_id=cn_id,
        alokasi_id=alokasi_id,
        division_id=division_id,
        user_id=g.current_user.id,
    )
    return jsonify({"message": "Alokasi CN berhasil dihapus.", "data": res}), 200


@cn_bp.route("/<uuid:cn_id>/koreksi", methods=["POST"])
@require_auth
@require_permission("cn.write")
def create_koreksi(cn_id):
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        raise ApiError("INVALID_JSON", "Payload request harus berformat JSON.", 400)

    division_id = _get_division_id(payload)
    res = CreditNoteService.create_koreksi(
        cn_id=cn_id,
        division_id=division_id,
        data=payload,
        user_id=g.current_user.id,
    )
    return jsonify({"message": "Koreksi Credit Note berhasil dibuat.", "data": res}), 201
