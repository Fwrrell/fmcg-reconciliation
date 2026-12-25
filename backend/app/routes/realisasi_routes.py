import io
import uuid
from datetime import datetime

from flask import Blueprint, g, jsonify, request, send_file
from werkzeug.exceptions import BadRequest, Forbidden, NotFound

from app.core.errors import ApiError
from app.core.security import require_auth, require_permission, assert_division_access
from app.services.realisasi_service import RealisasiService

realisasi_bp = Blueprint("realisasi", __name__, url_prefix="/api/realisasi")


def _get_division_id() -> uuid.UUID:
    div_str = request.headers.get("X-Division-Id") or request.args.get("division_id")
    div_id = None
    if not div_str and hasattr(g, "user") and g.user and g.user.last_division_id:
        div_id = g.user.last_division_id
    elif not div_str:
        raise BadRequest("Header X-Division-Id atau parameter division_id wajib disertakan.")
    else:
        try:
            div_id = uuid.UUID(div_str)
        except ValueError:
            raise BadRequest("Format division_id tidak valid.")

    if hasattr(g, "user") and g.user:
        assert_division_access(g.user, div_id)
    return div_id


@realisasi_bp.route("", methods=["GET"])
@require_auth
@require_permission("realisasi.read")
def list_realisasi():
    division_id = _get_division_id()
    promo_id_str = request.args.get("promo_id")
    promo_id = uuid.UUID(promo_id_str) if promo_id_str else None
    periode_month = request.args.get("periode_month")
    status = request.args.get("status")
    kategori = request.args.get("kategori")
    sumber = request.args.get("sumber")
    q = request.args.get("q")
    page = max(1, int(request.args.get("page", 1)))
    size = min(100, max(1, int(request.args.get("size", 25))))

    data, meta = RealisasiService.list_realisasi(
        division_id=division_id,
        promo_id=promo_id,
        periode_month=periode_month,
        status=status,
        kategori=kategori,
        sumber=sumber,
        q=q,
        page=page,
        size=size,
    )
    return jsonify({"data": data, "meta": meta}), 200


@realisasi_bp.route("/export.xlsx", methods=["GET"])
@require_auth
@require_permission("realisasi.export")
def export_realisasi():
    division_id = _get_division_id()
    periode_month = request.args.get("periode_month")
    status = request.args.get("status")
    q = request.args.get("q")

    xlsx_bytes = RealisasiService.export_to_xlsx(
        division_id=division_id,
        periode_month=periode_month,
        status=status,
        q=q,
    )
    filename = f"Export_Realisasi_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(
        io.BytesIO(xlsx_bytes),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=filename,
    )


@realisasi_bp.route("/<uuid:realisasi_id>", methods=["GET"])
@require_auth
@require_permission("realisasi.read")
def get_realisasi(realisasi_id):
    division_id = _get_division_id()
    try:
        detail = RealisasiService.get_realisasi_detail(realisasi_id, division_id)
        return jsonify({"data": detail}), 200
    except ValueError as e:
        raise NotFound(str(e))
    except PermissionError as e:
        raise Forbidden(str(e))


@realisasi_bp.route("/generate", methods=["POST"])
@require_auth
@require_permission("realisasi.create")
def generate_realisasi():
    division_id = _get_division_id()
    payload = request.get_json(silent=True) or {}
    periode_month = payload.get("periode_month")
    if not periode_month:
        raise BadRequest("periode_month wajib diisi (format: YYYY-MM).")

    promo_ids = None
    if "promo_ids" in payload and isinstance(payload["promo_ids"], list):
        promo_ids = [uuid.UUID(p) for p in payload["promo_ids"]]

    dry_run = bool(payload.get("dry_run", False))
    selected_entries = payload.get("selected_entries")
    if selected_entries is None and isinstance(payload.get("entri_ids"), list):
        selected_entries = payload.get("entri_ids")

    try:
        result = RealisasiService.generate_from_kwitansi(
            division_id=division_id,
            periode_month=periode_month,
            user_id=g.user.id,
            promo_ids=promo_ids,
            dry_run=dry_run,
            selected_entries=selected_entries,
        )
    except ValueError as e:
        raise BadRequest(str(e))
    return jsonify({"data": result}), 200


@realisasi_bp.route("", methods=["POST"])
@require_auth
@require_permission("realisasi.create")
def create_realisasi():
    division_id = _get_division_id()
    payload = request.get_json(silent=True)
    if not payload:
        raise BadRequest("Payload request harus berformat JSON.")

    has_programs = bool(payload.get("programs"))
    if not has_programs and not payload.get("promo_id"):
        raise BadRequest("promo_id wajib diisi (atau gunakan programs).")
    if not has_programs and "total_bruto" not in payload:
        raise BadRequest("total_bruto wajib diisi.")

    try:
        result = RealisasiService.create_manual_realisasi(
            division_id=division_id,
            user_id=g.user.id,
            data=payload,
        )
        return jsonify({"message": "Realisasi berhasil dibuat.", "data": result}), 201
    except ApiError:
        raise
    except ValueError as e:
        raise BadRequest(str(e))
    except Exception as e:
        raise BadRequest(str(e))


@realisasi_bp.route("/<uuid:realisasi_id>", methods=["PATCH"])
@require_auth
@require_permission("realisasi.create")
def update_realisasi(realisasi_id):
    division_id = _get_division_id()
    payload = request.get_json(silent=True)
    if not payload:
        raise BadRequest("Payload request harus berformat JSON.")

    try:
        result = RealisasiService.update_realisasi(
            realisasi_id=realisasi_id,
            user_id=g.user.id,
            data=payload,
        )
        return jsonify({"message": "Realisasi berhasil diperbarui.", "data": result}), 200
    except ApiError:
        raise
    except PermissionError as e:
        raise Forbidden(str(e))
    except ValueError as e:
        raise BadRequest(str(e))


@realisasi_bp.route("/<uuid:realisasi_id>/nd", methods=["PATCH"])
@require_auth
@require_permission("realisasi.create")
def update_realisasi_nd(realisasi_id):
    division_id = _get_division_id()
    payload = request.get_json(silent=True)
    if payload is None:
        raise BadRequest("Payload request harus berformat JSON.")

    try:
        result = RealisasiService.update_nd_pembanding(
            realisasi_id=realisasi_id,
            division_id=division_id,
            user_id=g.user.id,
            data=payload,
        )
        return jsonify({"message": "Data ND & pembanding berhasil diperbarui.", "data": result}), 200
    except PermissionError as e:
        raise Forbidden(str(e))
    except ValueError as e:
        raise BadRequest(str(e))


@realisasi_bp.route("/<uuid:realisasi_id>/submit", methods=["POST"])
@require_auth
@require_permission("realisasi.create")
def submit_realisasi(realisasi_id):
    try:
        res = RealisasiService.submit_realisasi(realisasi_id, g.user.id)
        return jsonify({"message": "Realisasi berhasil diajukan untuk approval.", "data": res}), 200
    except ValueError as e:
        raise BadRequest(str(e))


@realisasi_bp.route("/<uuid:realisasi_id>/approve", methods=["POST"])
@require_auth
@require_permission("realisasi.approve")
def approve_realisasi(realisasi_id):
    try:
        res = RealisasiService.approve_realisasi(realisasi_id, g.user.id)
        return jsonify({"message": "Realisasi berhasil disetujui (APPROVED).", "data": res}), 200
    except PermissionError as e:
        raise Forbidden(str(e))
    except ValueError as e:
        raise BadRequest(str(e))


@realisasi_bp.route("/<uuid:realisasi_id>/reject", methods=["POST"])
@require_auth
@require_permission("realisasi.approve")
def reject_realisasi(realisasi_id):
    payload = request.get_json(silent=True) or {}
    reason = payload.get("reason") or payload.get("catatan") or ""
    try:
        res = RealisasiService.reject_realisasi(realisasi_id, g.user.id, reason)
        return jsonify({"message": "Realisasi ditolak.", "data": res}), 200
    except ValueError as e:
        raise BadRequest(str(e))


@realisasi_bp.route("/<uuid:realisasi_id>/void", methods=["POST"])
@require_auth
@require_permission("realisasi.approve")
def void_realisasi(realisasi_id):
    payload = request.get_json(silent=True) or {}
    reason = payload.get("reason") or ""
    try:
        result = RealisasiService.void_realisasi(realisasi_id, g.user.id, reason)
        return jsonify({"message": "Realisasi berhasil dibatalkan (CANCELLED).", "data": result}), 200
    except PermissionError as e:
        raise Forbidden(str(e))
    except ValueError as e:
        raise BadRequest(str(e))
