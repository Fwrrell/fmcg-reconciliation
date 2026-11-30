import uuid

from flask import Blueprint, g, jsonify, request

from app.core.errors import ApiError
from app.core.security import assert_division_access, require_auth, require_permission
from app.services.cn_usage_service import CnUsageService

cn_usage_bp = Blueprint("cn_usage", __name__, url_prefix="/api/cn-terpakai")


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


@cn_usage_bp.route("", methods=["GET"])
@require_auth
@require_permission("cn.read")
def list_cn_usages():
    division_id = _get_division_id()
    cn_id_str = request.args.get("cn_id")
    cn_id = None
    if cn_id_str:
        try:
            cn_id = uuid.UUID(cn_id_str)
        except ValueError:
            raise ApiError("VALIDATION_ERROR", "Format cn_id tidak valid.", 422)

    page = max(1, _parse_int_arg("page", 1))
    size = min(100, max(1, _parse_int_arg("size", 25)))

    data, meta = CnUsageService.list_usages(
        division_id=division_id,
        periode_from=request.args.get("periode_from"),
        periode_to=request.args.get("periode_to"),
        status=request.args.get("status"),
        sumber=request.args.get("sumber"),
        cn_id=cn_id,
        q=request.args.get("q"),
        page=page,
        size=size,
    )
    return jsonify({"data": data, "meta": meta}), 200


@cn_usage_bp.route("", methods=["POST"])
@require_auth
@require_permission("cn.usage")
def create_cn_usage():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ApiError("INVALID_JSON", "Payload request harus berformat JSON.", 400)

    division_id = _get_division_id(payload)
    result = CnUsageService.create_usage(
        division_id=division_id,
        data=payload,
        user_id=g.current_user.id,
    )
    return jsonify(
        {
            "message": "Dokumen pemakaian CN berhasil dibuat.",
            "data": result,
            "warnings": result.get("warnings", []),
        }
    ), 201


@cn_usage_bp.route("/<uuid:usage_id>", methods=["GET"])
@require_auth
@require_permission("cn.read")
def get_cn_usage(usage_id):
    division_id = _get_division_id()
    detail = CnUsageService.get_usage_detail(usage_id, division_id)
    return jsonify({"data": detail}), 200


@cn_usage_bp.route("/<uuid:usage_id>", methods=["PATCH"])
@require_auth
@require_permission("cn.usage")
def update_cn_usage(usage_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ApiError("INVALID_JSON", "Payload request harus berformat JSON.", 400)

    division_id = _get_division_id(payload)
    result = CnUsageService.update_usage(
        usage_id=usage_id,
        division_id=division_id,
        data=payload,
        user_id=g.current_user.id,
    )
    return jsonify(
        {
            "message": "Dokumen pemakaian CN berhasil diperbarui.",
            "data": result,
            "warnings": result.get("warnings", []),
        }
    ), 200


@cn_usage_bp.route("/<uuid:usage_id>/submit", methods=["POST"])
@require_auth
@require_permission("cn.usage")
def submit_cn_usage(usage_id):
    division_id = _get_division_id()
    res = CnUsageService.submit_usage(
        usage_id=usage_id, user_id=g.current_user.id, division_id=division_id
    )
    return jsonify(
        {"message": "Dokumen pemakaian CN berhasil diajukan.", "data": res}
    ), 200


@cn_usage_bp.route("/<uuid:usage_id>/approve", methods=["POST"])
@require_auth
@require_permission("cn.approve")
def approve_cn_usage(usage_id):
    division_id = _get_division_id()
    res = CnUsageService.approve_usage(
        usage_id=usage_id, user_id=g.current_user.id, division_id=division_id
    )
    return jsonify(
        {"message": "Dokumen pemakaian CN berhasil disetujui.", "data": res}
    ), 200


@cn_usage_bp.route("/<uuid:usage_id>/reject", methods=["POST"])
@require_auth
@require_permission("cn.approve")
def reject_cn_usage(usage_id):
    division_id = _get_division_id()
    payload = request.get_json(silent=True) or {}
    reason = payload.get("reason") or payload.get("catatan") or ""
    res = CnUsageService.reject_usage(
        usage_id=usage_id,
        user_id=g.current_user.id,
        reason=reason,
        division_id=division_id,
    )
    return jsonify({"message": "Dokumen pemakaian CN ditolak.", "data": res}), 200


@cn_usage_bp.route("/<uuid:usage_id>/koreksi", methods=["POST"])
@require_auth
@require_permission("cn.usage")
def create_cn_usage_koreksi(usage_id):
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        raise ApiError("INVALID_JSON", "Payload request harus berformat JSON.", 400)

    division_id = _get_division_id(payload)
    res = CnUsageService.create_koreksi(
        usage_id=usage_id,
        division_id=division_id,
        data=payload,
        user_id=g.current_user.id,
    )
    return jsonify(
        {"message": "Dokumen koreksi pemakaian CN berhasil dibuat.", "data": res}
    ), 201


@cn_usage_bp.route("/<uuid:usage_id>/usulan", methods=["GET"])
@require_auth
@require_permission("cn.read")
def suggest_cn_usage_links(usage_id):
    division_id = _get_division_id()
    links = CnUsageService.suggest_links(usage_id=usage_id, division_id=division_id)
    return jsonify({"data": links}), 200


@cn_usage_bp.route("/<uuid:usage_id>/link/<uuid:link_id>", methods=["PATCH"])
@require_auth
@require_permission("cn.usage")
def confirm_cn_usage_link(usage_id, link_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ApiError("INVALID_JSON", "Payload request harus berformat JSON.", 400)

    if "cn_amounts" in payload or "pemakaian_cn" in payload:
        raise ApiError(
            "VALIDATION_ERROR",
            "Konfirmasi link tidak dapat mengubah nominal pemakaian CN.",
            422,
        )

    division_id = _get_division_id(payload)
    res = CnUsageService.confirm_link(
        usage_id=usage_id,
        link_id=link_id,
        division_id=division_id,
        status=payload.get("status", ""),
        nominal=payload.get("nominal"),
        user_id=g.current_user.id,
    )
    return jsonify(
        {"message": "Status pasangan CN-DO berhasil diperbarui.", "data": res}
    ), 200
