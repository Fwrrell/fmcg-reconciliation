from datetime import datetime
import uuid
from flask import Blueprint, Response, current_app, g, jsonify, request
from werkzeug.exceptions import BadRequest

from app.core.security import require_auth, require_permission, assert_division_access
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
