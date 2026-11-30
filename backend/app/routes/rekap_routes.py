from datetime import datetime
import uuid
from flask import Blueprint, Response, current_app, g, jsonify, request
from werkzeug.exceptions import BadRequest

from app.core.errors import ApiError
from app.core.security import require_auth, require_permission, assert_division_access
from app.services.aging_service import AgingService
from app.services.rekap_service import RekapService

rekap_bp = Blueprint("rekap", __name__, url_prefix="/api/rekap")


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


@rekap_bp.route("/program", methods=["GET"])
@require_auth
@require_permission("rekap.read")
def get_rekap():
    division_id = _get_division_id()
    promo_id_str = request.args.get("promo_id")
    promo_id = uuid.UUID(promo_id_str) if promo_id_str else None
    periode_month = request.args.get("periode_month")
    periode_from = request.args.get("periode_from") or periode_month
    periode_to = request.args.get("periode_to") or periode_month
    if periode_from and len(periode_from) > 7:
        periode_from = periode_from[:7]
    if periode_to and len(periode_to) > 7:
        periode_to = periode_to[:7]
    q = request.args.get("q")
    page = max(1, int(request.args.get("page", 1)))
    size = min(100, max(1, int(request.args.get("size", 25))))

    data, meta, summary = RekapService.get_rekap_program(
        division_id=division_id,
        periode_from=periode_from,
        periode_to=periode_to,
        promo_id=promo_id,
        q=q,
        page=page,
        size=size,
    )
    return jsonify({"data": data, "meta": meta, "summary": summary}), 200


@rekap_bp.route("/program/export.xlsx", methods=["GET"])
@require_auth
@require_permission("rekap.read")
def export_rekap():
    division_id = _get_division_id()
    periode_month = request.args.get("periode_month")
    periode_from = request.args.get("periode_from") or periode_month
    periode_to = request.args.get("periode_to") or periode_month
    if periode_from and len(periode_from) > 7:
        periode_from = periode_from[:7]
    if periode_to and len(periode_to) > 7:
        periode_to = periode_to[:7]

    xlsx_bytes = RekapService.export_rekap_excel(
        division_id=division_id,
        periode_from=periode_from,
        periode_to=periode_to,
    )

    filename = f"rekap_program_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return Response(
        xlsx_bytes,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


def _get_division_id_api() -> uuid.UUID:
    div_str = request.headers.get("X-Division-Id") or request.args.get("division_id")
    user = getattr(g, "current_user", None) or getattr(g, "user", None)
    if not div_str:
        if user and user.last_division_id:
            div_id = user.last_division_id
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

    if user:
        assert_division_access(user, div_id)
    return div_id


def _parse_uuid_arg(name: str) -> uuid.UUID | None:
    raw = request.args.get(name)
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError:
        raise ApiError("VALIDATION_ERROR", f"Format {name} tidak valid.", 422)


def _parse_int_arg(name: str, default: int) -> int:
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        raise ApiError("VALIDATION_ERROR", f"Parameter {name} harus berupa angka.", 422)


def _periode_args() -> tuple[str | None, str | None]:
    periode_month = request.args.get("periode_month")
    periode_from = request.args.get("periode_from") or periode_month or None
    periode_to = request.args.get("periode_to") or periode_month or None
    return periode_from, periode_to


@rekap_bp.route("/aging", methods=["GET"])
@require_auth
@require_permission("rekap.read")
def get_rekap_aging():
    division_id = _get_division_id_api()
    promo_id = _parse_uuid_arg("promo_id")
    periode_from, periode_to = _periode_args()
    status = request.args.get("status") or None
    q = request.args.get("q") or None
    page = max(1, _parse_int_arg("page", 1))
    size = min(100, max(1, _parse_int_arg("size", 25)))

    data, meta, summary = AgingService.get_aging(
        division_id=division_id,
        periode_from=periode_from,
        periode_to=periode_to,
        promo_id=promo_id,
        status=status,
        q=q,
        page=page,
        size=size,
    )
    return jsonify({"data": data, "meta": meta, "summary": summary}), 200


@rekap_bp.route("/aging/detail", methods=["GET"])
@require_auth
@require_permission("rekap.read")
def get_rekap_aging_detail():
    division_id = _get_division_id_api()
    promo_id = _parse_uuid_arg("promo_id")
    periode_from, periode_to = _periode_args()
    status = request.args.get("status") or None
    page = max(1, _parse_int_arg("page", 1))
    size = min(100, max(1, _parse_int_arg("size", 25)))

    data, meta, summary = AgingService.get_aging_detail(
        division_id=division_id,
        status=status,
        periode_from=periode_from,
        periode_to=periode_to,
        promo_id=promo_id,
        page=page,
        size=size,
    )
    return jsonify({"data": data, "meta": meta, "summary": summary}), 200


@rekap_bp.route("/selisih-definisi", methods=["GET"])
@require_auth
@require_permission("rekap.read")
def get_selisih_definisi():
    division_id = _get_division_id_api()
    periode_from, periode_to = _periode_args()

    data = AgingService.get_selisih_definisi(
        division_id=division_id,
        periode_from=periode_from,
        periode_to=periode_to,
    )
    return jsonify(
        {
            "data": data,
            "meta": {"total": len(data), "page": 1, "size": len(data) or 25, "total_pages": 1},
            "summary": {"count": len(data)},
        }
    ), 200


@rekap_bp.route("/aging/export.xlsx", methods=["GET"])
@require_auth
@require_permission("rekap.export")
def export_aging():
    division_id = _get_division_id_api()
    promo_id = _parse_uuid_arg("promo_id")
    periode_from, periode_to = _periode_args()
    status = request.args.get("status") or None
    q = request.args.get("q") or None

    xlsx_bytes = AgingService.export_aging_excel(
        division_id=division_id,
        periode_from=periode_from,
        periode_to=periode_to,
        promo_id=promo_id,
        status=status,
        q=q,
    )
    filename = f"rekap_aging_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return Response(
        xlsx_bytes,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@rekap_bp.route("/buku-besar/export.xlsx", methods=["GET"])
@require_auth
@require_permission("rekap.export")
def export_buku_besar():
    division_id = _get_division_id_api()
    periode_from, periode_to = _periode_args()

    xlsx_bytes = AgingService.export_buku_besar_excel(
        division_id=division_id,
        periode_from=periode_from,
        periode_to=periode_to,
    )
    filename = f"buku_besar_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return Response(
        xlsx_bytes,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
