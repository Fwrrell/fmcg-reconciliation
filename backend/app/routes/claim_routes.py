import io
import uuid
from datetime import datetime
from decimal import Decimal
from flask import Blueprint, current_app, g, jsonify, request, send_file
from werkzeug.exceptions import BadRequest, Forbidden, NotFound

from app.core.security import require_auth, require_permission, assert_division_access
from app.services.allocation_service import AllocationService
from app.services.claim_service import ClaimService
from app.models.claim import Claim, ClaimProgram
from app.models.promo import Promo
from app.utils.money import format_ppn_type_label
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

claim_bp = Blueprint("claim", __name__, url_prefix="/api/claim")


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


@claim_bp.route("/export.xlsx", methods=["GET"])
@require_auth
@require_permission("claim.export")
def export_claims():
    division_id = _get_division_id()
    status = request.args.get("status")
    principal_status = request.args.get("principal_status")
    periode_from = request.args.get("periode_from")
    periode_to = request.args.get("periode_to")
    q = request.args.get("q")

    query = Claim.query.filter_by(division_id=division_id)
    if status == "HIDDEN":
        query = query.filter(Claim.is_hidden.is_(True))
    elif status:
        query = query.filter(Claim.status == status)
    if principal_status:
        query = query.filter(Claim.principal_status == principal_status)
    if periode_from:
        from datetime import date as _date
        query = query.filter(Claim.tgl_claim >= datetime.strptime(periode_from, "%Y-%m-%d").date())
    if periode_to:
        from datetime import date as _date2
        query = query.filter(Claim.tgl_claim <= datetime.strptime(periode_to, "%Y-%m-%d").date())
    if q:
        term = f"%{q.strip()}%"
        query = query.filter(Claim.no_claim.ilike(term))
    rows = query.order_by(Claim.tgl_claim.desc()).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Data Claim"
    headers = [
        "Tanggal Claim", "No Claim", "Periode", "Jenis PPN", "Tarif PPN (%)", "Tarif PPh (%)",
        "DPP", "PPN", "PPh", "Total Claim", "Status Internal", "Status Principal",
        "Disetujui Principal", "Program", "Catatan",
    ]
    ws.append(headers)
    hfont = Font(bold=True, color="FFFFFF")
    hfill = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
    for cell in ws[1]:
        cell.font = hfont
        cell.fill = hfill
        ws.column_dimensions[cell.column_letter].width = 18
    for c in rows:
        kode_list = ", ".join(
            cp.promo.kode_promo for cp in c.programs if cp.promo
        ) or "-"
        ws.append([
            c.tgl_claim.isoformat() if c.tgl_claim else "",
            c.no_claim,
            c.tgl_claim.strftime("%Y-%m") if c.tgl_claim else "",
            format_ppn_type_label(getattr(c, "ppn_type", None)),
            float(c.ppn_rate) if getattr(c, "ppn_rate", None) is not None else "",
            float(c.pph_rate) if getattr(c, "pph_rate", None) is not None else "",
            float(c.dpp) if c.dpp is not None else "",
            float(c.ppn_amount) if c.ppn_amount is not None else "",
            float(c.pph_amount) if c.pph_amount is not None else "",
            float(c.total_claim),
            c.status,
            c.principal_status or "",
            float(c.amount_approved) if c.amount_approved is not None else "",
            kode_list,
            c.catatan or "",
        ])
    money_cols = [7, 8, 9, 10, 13]
    for row in ws.iter_rows(min_row=2):
        for idx in money_cols:
            row[idx - 1].number_format = "#,##0.00"
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"Export_Claim_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(
        buf,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=filename,
    )


@claim_bp.route("", methods=["GET"])
@require_auth
@require_permission("claim.read")
def list_claims():
    division_id = _get_division_id()
    promo_id_str = request.args.get("promo_id")
    promo_id = uuid.UUID(promo_id_str) if promo_id_str else None
    status = request.args.get("status")
    principal_status = request.args.get("principal_status") or request.args.get("status_principal")
    periode_from = request.args.get("periode_from")
    periode_to = request.args.get("periode_to")
    q = request.args.get("q")
    for_assign = request.args.get("for_assign", "").strip().lower() == "true"
    page = max(1, int(request.args.get("page", 1)))
    size = min(100, max(1, int(request.args.get("size", 25))))

    data, meta = ClaimService.list_claims(
        division_id=division_id,
        promo_id=promo_id,
        status=status,
        principal_status=principal_status,
        periode_from=periode_from,
        periode_to=periode_to,
        q=q,
        for_assign=for_assign,
        page=page,
        size=size,
    )
    return jsonify({"data": data, "meta": meta}), 200


@claim_bp.route("/<uuid:claim_id>", methods=["GET"])
@require_auth
@require_permission("claim.read")
def get_claim(claim_id):
    division_id = _get_division_id()
    try:
        detail = ClaimService.get_claim_detail(claim_id, division_id)
        return jsonify({"data": detail}), 200
    except ValueError as e:
        raise NotFound(str(e))
    except PermissionError as e:
        raise Forbidden(str(e))


@claim_bp.route("", methods=["POST"])
@require_auth
@require_permission("claim.create")
def create_claim():
    division_id = _get_division_id()
    payload = request.get_json(silent=True)
    if not payload:
        raise BadRequest("Payload request harus berformat JSON.")

    if not payload.get("no_claim"):
        raise BadRequest("no_claim wajib diisi.")

    try:
        result = ClaimService.create_claim(
            division_id=division_id,
            user_id=g.user.id,
            data=payload,
        )
        return jsonify({"message": "Claim berhasil dibuat.", "data": result}), 201
    except ValueError as e:
        raise BadRequest(str(e))


@claim_bp.route("/<uuid:claim_id>/submit", methods=["POST"])
@require_auth
@require_permission("claim.create")
def submit_claim(claim_id):
    try:
        res = ClaimService.submit_claim(claim_id, g.user.id)
        return jsonify({"message": "Claim berhasil diajukan untuk approval.", "data": res}), 200
    except ValueError as e:
        raise BadRequest(str(e))


@claim_bp.route("/<uuid:claim_id>/approve", methods=["POST"])
@require_auth
@require_permission("claim.approve")
def approve_claim(claim_id):
    try:
        res = ClaimService.approve_claim(claim_id, g.user.id)
        return jsonify({"message": "Claim berhasil disetujui (APPROVED).", "data": res}), 200
    except PermissionError as e:
        raise Forbidden(str(e))
    except ValueError as e:
        raise BadRequest(str(e))


@claim_bp.route("/<uuid:claim_id>/reject", methods=["POST"])
@require_auth
@require_permission("claim.approve")
def reject_claim(claim_id):
    payload = request.get_json(silent=True) or {}
    reason = payload.get("reason") or payload.get("catatan") or ""
    try:
        res = ClaimService.reject_claim(claim_id, g.user.id, reason)
        return jsonify({"message": "Claim ditolak.", "data": res}), 200
    except ValueError as e:
        raise BadRequest(str(e))


@claim_bp.route("/<uuid:claim_id>/principal-status", methods=["POST"])
@require_auth
@require_permission("claim.principal")
def update_principal_status(claim_id):
    payload = request.get_json(silent=True)
    if not payload or not (payload.get("principal_status") or payload.get("status_principal")):
        raise BadRequest("principal_status wajib diisi.")

    try:
        res = ClaimService.update_principal_status(claim_id, g.user.id, payload)
        return jsonify({"message": "Status prinsipal berhasil diperbarui.", "data": res}), 200
    except ValueError as e:
        raise BadRequest(str(e))


@claim_bp.route("/<uuid:claim_id>/alokasi/suggest", methods=["GET"])
@require_auth
@require_permission("claim.allocate")
def suggest_alokasi(claim_id):
    division_id = _get_division_id()
    try:
        suggestions = AllocationService.suggest_allocations(claim_id, division_id)
        return jsonify({"data": suggestions}), 200
    except ValueError as e:
        raise NotFound(str(e))


@claim_bp.route("/<uuid:claim_id>/alokasi", methods=["POST"])
@require_auth
@require_permission("claim.allocate")
def allocate(claim_id):
    payload = request.get_json(silent=True)
    if (
        not payload
        or (not payload.get("realisasi_baris_id") and not payload.get("promo_entri_id"))
        or "nominal" not in payload
    ):
        raise BadRequest("realisasi_baris_id atau promo_entri_id serta nominal wajib diisi.")

    baris_id = (
        uuid.UUID(str(payload["realisasi_baris_id"]))
        if payload.get("realisasi_baris_id")
        else None
    )
    entri_id = (
        uuid.UUID(str(payload["promo_entri_id"]))
        if payload.get("promo_entri_id")
        else None
    )
    nominal = Decimal(str(payload["nominal"]))
    catatan = payload.get("catatan")

    try:
        res = AllocationService.allocate_claim(
            claim_id=claim_id,
            realisasi_baris_id=baris_id,
            promo_entri_id=entri_id,
            nominal=nominal,
            user_id=g.user.id,
            catatan=catatan,
        )
        return jsonify({"message": "Alokasi berhasil disimpan.", "data": res}), 201
    except ValueError as e:
        if (
            "CLAIM_ALOKASI_OVER" in str(e)
            or "BARIS_ALOKASI_OVER" in str(e)
            or "ENTRI_ALOKASI_OVER" in str(e)
        ):
            return jsonify({"error": {"code": "CLAIM_ALOKASI_OVER", "message": str(e)}}), 422
        raise BadRequest(str(e))


@claim_bp.route("/<uuid:claim_id>/alokasi/<uuid:alokasi_id>", methods=["DELETE"])
@require_auth
@require_permission("claim.allocate")
def delete_alokasi(claim_id, alokasi_id):
    try:
        AllocationService.remove_alokasi(claim_id, alokasi_id, g.user.id)
        return jsonify({"message": "Alokasi berhasil dihapus."}), 200
    except ValueError as e:
        raise BadRequest(str(e))
