import io
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from flask import Blueprint, g, jsonify, request, send_file
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import func, or_
from werkzeug.exceptions import BadRequest, Forbidden, NotFound, UnprocessableEntity

from app import db
from app.models.audit import PromoAudit
from app.models.document import Document
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris
from app.models.user import AppUser, Division
from app.services.budget_service import (
    ACTIVE_STATUSES,
    BUDGET_TOLERANCE,
    budget_summary,
    get_budget_usage,
    get_claim_usage_for_promos,
    get_promo_entri_stats,
    has_active_budget,
    sync_promo_visibility,
    validate_entri_budget,
    visibility_status_for,
)
from app.services.promo_service import PromoService, _compute_pph
from app.utils.money import calculate_dpp, normalize_promo_code, quantize_money
from app.utils.security import require_auth, require_permission
from app.utils.upload import render_preview_png

promo_bp = Blueprint("promo", __name__, url_prefix="/api/promo")

logger = logging.getLogger(__name__)

def _get_entri(entri_id: uuid.UUID):
    entri = db.session.get(PromoEntri, entri_id)
    if not entri:
        raise NotFound("Entri tidak ditemukan.")
    if not g.user.is_admin and entri.division_id != g.user.last_division_id:
        raise Forbidden("Entri ini milik divisi lain.")
    return entri


def _to_date(val):
    if not val:
        return None
    if isinstance(val, datetime):
        return val
    try:
        return datetime.fromisoformat(str(val))
    except Exception:
        return None


@promo_bp.route("/master", methods=["GET"])
@require_auth
@require_permission("promo.read")
def search_master():
    division_id_str = request.args.get("division_id")
    if not division_id_str:
        raise BadRequest("Parameter division_id wajib diisi.")

    try:
        division_id = uuid.UUID(division_id_str)
    except ValueError:
        raise BadRequest("Format division_id tidak valid.")

    query = request.args.get("q", "").strip()
    jenis = request.args.get("jenis", "").strip()
    status_filter = request.args.get("status", "").strip().upper()
    for_assign = request.args.get("for_assign", "").strip().lower() == "true"
    assign_context = request.args.get("assign_context", "realisasi").strip().lower()
    page = max(1, int(request.args.get("page", 1)))
    size = min(100, max(1, int(request.args.get("size", 50))))

    stmt = db.session.query(Promo).filter_by(division_id=division_id)
    if jenis:
        stmt = stmt.filter_by(jenis_promo=jenis)
    if query:
        q_norm = normalize_promo_code(query)
        stmt = stmt.filter(
            (Promo.kode_promo_norm.ilike(f"%{q_norm}%"))
            | (Promo.nama_promo.ilike(f"%{query}%"))
        )

    if not for_assign:
        if status_filter == "HIDDEN":
            stmt = stmt.filter(Promo.is_hidden.is_(True))
        elif status_filter in ("DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "ARCHIVED"):
            stmt = stmt.filter(Promo.status == status_filter)
            if not query:
                stmt = stmt.filter(Promo.is_hidden.is_(False))
        elif not query:
            stmt = stmt.filter(Promo.is_hidden.is_(False))
    else:
        stmt = stmt.filter(~Promo.status.in_(("REJECTED", "ARCHIVED")))

    all_promos = stmt.order_by(Promo.created_at.desc()).all()
    all_ids = [p.id for p in all_promos]
    usage_map = get_budget_usage(all_ids)
    claim_map = get_claim_usage_for_promos(all_ids)
    entri_stats_map = get_promo_entri_stats(all_ids)

    filtered_promos = []
    for p in all_promos:
        used = usage_map.get(p.id, Decimal("0.00"))
        claim_used = claim_map.get(p.id, Decimal("0.00"))
        summary = budget_summary(p, used, claim_used=claim_used)
        if for_assign and has_active_budget(p):
            if assign_context == "claim":
                if (summary["claim_remaining"] or 0.0) <= float(BUDGET_TOLERANCE):
                    continue
            else:
                if (summary["budget_remaining"] or 0.0) <= float(BUDGET_TOLERANCE):
                    continue
        filtered_promos.append((p, summary))

    total = len(filtered_promos)
    page_items = filtered_promos[(page - 1) * size : page * size]

    data = []
    for p, summary in page_items:
        stats = entri_stats_map.get(p.id, {"entri_count": 0, "entri_active_total": 0.0})
        data.append(
            {
                "id": str(p.id),
                "kode_promo": p.kode_promo,
                "nama_promo": p.nama_promo,
                "jenis_promo": p.jenis_promo,
                "periode_type": p.periode_type,
                "periode_month": p.periode_month,
                "is_ppn_included": bool(p.is_ppn_included),
                "ppn_rate": float(p.ppn_rate or 11.0),
                "budget_dpp": float(p.budget_dpp) if p.budget_dpp is not None else None,
                "budget_gross": summary["budget_gross"],
                "budget_soft": float(p.budget_soft) if p.budget_soft is not None else None,
                "budget_used": summary["budget_used"],
                "budget_remaining": summary["budget_remaining"],
                "claim_used": summary.get("claim_used", 0.0),
                "claim_remaining": summary.get("claim_remaining"),
                "entri_count": stats["entri_count"],
                "entri_active_total": stats["entri_active_total"],
                "is_claimable": p.is_claimable,
                "status": p.status,
                "is_hidden": bool(p.is_hidden),
                "hidden_reason": p.hidden_reason,
                "visibility_status": visibility_status_for(p.status, bool(p.is_hidden)),
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
        )

    total_pages = (total + size - 1) // size if total > 0 else 1

    return jsonify({
        "data": data,
        "meta": {
            "total": total,
            "page": page,
            "size": size,
            "total_pages": total_pages,
        }
    }), 200


@promo_bp.route("/master/<uuid:promo_id>", methods=["GET"])
@require_auth
@require_permission("promo.read")
def get_master_detail(promo_id):
    detail = PromoService.get_master_promo_detail(promo_id, g.user)
    return jsonify({"data": detail}), 200


@promo_bp.route("/master", methods=["POST"])
@require_auth
@require_permission("promo.create")
def create_master():
    payload = request.get_json() or {}
    division_id_str = payload.get("division_id")
    if not division_id_str:
        raise BadRequest("Parameter division_id wajib diisi.")

    try:
        division_id = uuid.UUID(division_id_str)
    except ValueError:
        raise BadRequest("Format division_id tidak valid.")

    if not g.user.is_admin and division_id != g.user.last_division_id:
        raise Forbidden("Anda tidak memiliki akses ke divisi ini.")

    payload["division_id"] = division_id
    new_promo = PromoService.create_master_promo(payload, g.user.id)
    PromoService.log_audit("promo", new_promo.id, "CREATE", g.user.id, division_id)
    db.session.commit()

    return jsonify({
        "message": "Master promo berhasil dibuat.",
        "data": {
            "id": str(new_promo.id),
            "kode_promo": new_promo.kode_promo,
            "nama_promo": new_promo.nama_promo,
            "jenis_promo": new_promo.jenis_promo,
            "periode_type": new_promo.periode_type,
            "budget_dpp": float(new_promo.budget_dpp) if new_promo.budget_dpp is not None else None,
            "budget_gross": float(new_promo.budget_gross) if new_promo.budget_gross is not None else None,
        }
    }), 201


@promo_bp.route("/master/<uuid:promo_id>", methods=["PATCH"])
@require_auth
@require_permission("promo.create")
def update_master(promo_id):
    promo = db.session.get(Promo, promo_id)
    if not promo:
        raise NotFound("Master promo tidak ditemukan.")

    if not g.user.is_admin and promo.division_id != g.user.last_division_id:
        raise Forbidden("Anda tidak memiliki akses ke divisi promo ini.")

    payload = request.get_json() or {}
    if "nama_promo" in payload:
        promo.nama_promo = payload["nama_promo"].strip() or "-"
    if "jenis_promo" in payload:
        promo.jenis_promo = payload["jenis_promo"]
    if "periode_type" in payload:
        promo.periode_type = payload["periode_type"]
    if "periode_month" in payload:
        promo.periode_month = payload["periode_month"]
    if "periode_start" in payload:
        promo.periode_start = _to_date(payload["periode_start"])
    if "periode_end" in payload:
        promo.periode_end = _to_date(payload["periode_end"])
    if "is_claimable" in payload:
        promo.is_claimable = bool(payload["is_claimable"])
    if "is_ppn_included" in payload:
        promo.is_ppn_included = bool(payload["is_ppn_included"])
    if "ppn_rate" in payload and payload["ppn_rate"] is not None:
        promo.ppn_rate = float(payload["ppn_rate"])

    ppn_rate = float(promo.ppn_rate or 11.0)
    if "budget_gross" in payload:
        bg = payload["budget_gross"]
        if bg is not None and float(bg) > 0:
            promo.budget_gross = float(quantize_money(bg))
            promo.budget_dpp = calculate_dpp(promo.budget_gross, promo.is_ppn_included, ppn_rate)
        else:
            promo.budget_gross = None
            promo.budget_dpp = None
    elif "budget_dpp" in payload:
        bd = payload["budget_dpp"]
        if bd is not None and float(bd) > 0:
            dpp_dec = quantize_money(bd)
            promo.budget_dpp = float(dpp_dec)
            if promo.is_ppn_included:
                promo.budget_gross = float(
                    quantize_money(dpp_dec * (Decimal("1") + Decimal(str(ppn_rate)) / Decimal("100")))
                )
            else:
                promo.budget_gross = float(dpp_dec)
        else:
            promo.budget_dpp = None
            promo.budget_gross = None

    sync_promo_visibility([promo.id])
    PromoService.log_audit("promo", promo.id, "UPDATE", g.user.id, promo.division_id)
    promo.updated_at = datetime.now(timezone.utc)
    db.session.commit()

    return jsonify({
        "message": "Master promo berhasil diperbarui.",
        "data": {
            "id": str(promo.id),
            "kode_promo": promo.kode_promo,
            "nama_promo": promo.nama_promo,
            "jenis_promo": promo.jenis_promo,
            "budget_dpp": float(promo.budget_dpp) if promo.budget_dpp is not None else None,
            "budget_gross": float(promo.budget_gross) if promo.budget_gross is not None else None,
            "is_hidden": bool(promo.is_hidden),
        }
    }), 200


@promo_bp.route("/entri/manual", methods=["POST"])
@require_auth
@require_permission("promo.create")
def submit_manual_entry():
    payload = request.get_json()
    if not payload:
        raise BadRequest("Payload JSON tidak valid.")

    division_id_str = payload.get("division_id")
    if not division_id_str:
        raise BadRequest("division_id wajib diisi.")

    division_id = uuid.UUID(division_id_str)
    if not g.user.is_admin and division_id != g.user.last_division_id:
        raise Forbidden("Anda tidak punya akses ke divisi ini.")

    promo_id_str = payload.get("promo_id")
    if promo_id_str:
        promo_id = uuid.UUID(promo_id_str)
    else:
        # Ensure OCR/manual fallback auto-creation never populates budget_gross/budget_dpp from entry nominal.
        promo_payload = {k: v for k, v in payload.items() if k not in ("budget_gross", "budget_dpp")}
        new_promo = PromoService.get_or_create_promo(promo_payload, g.user.id)
        promo_id = new_promo.id
        PromoService.log_audit("promo", new_promo.id, "CREATE", g.user.id, division_id)

    nominal = payload.get("nominal")
    if not nominal or float(nominal) <= 0:
        raise UnprocessableEntity("Nominal kwitansi tidak boleh 0.")

    validate_entri_budget(promo_id, quantize_money(nominal))

    submit_now = bool(payload.get("submit_now") or payload.get("status") == "SUBMITTED")
    initial_status = "SUBMITTED" if submit_now else "DRAFT"
    submitted_at = datetime.now(timezone.utc) if submit_now else None

    pph_rate = payload.get("pph_rate")
    pph_amount = payload.get("pph_amount")
    if pph_rate is not None and pph_amount is None:
        pph_amount = _compute_pph(
            float(nominal),
            bool(payload.get("is_ppn_included", True)),
            float(payload.get("ppn_rate", 11.0)),
            float(pph_rate),
        )

    new_entri = PromoEntri(
        promo_id=promo_id,
        division_id=division_id,
        outlet_name=payload.get("outlet_name"),
        no_dokumen=payload.get("no_dokumen"),
        tgl_dokumen=_to_date(payload.get("tgl_dokumen")),
        periode_month=payload.get("periode_month"),
        nominal=nominal,
        is_ppn_included=payload.get("is_ppn_included", True),
        kriteria=payload.get("kriteria", "UMUM"),
        source="MANUAL",
        status=initial_status,
        submitted_at=submitted_at,
        pph_rate=float(pph_rate) if pph_rate is not None else None,
        pph_amount=float(pph_amount) if pph_amount is not None else None,
        created_by=g.user.id,
        provenance={"source": "HUMAN", "note": "Input manual tanpa scan"},
    )

    db.session.add(new_entri)
    db.session.flush()
    sync_promo_visibility([promo_id])
    PromoService.log_audit(
        "promo_entri", new_entri.id, "CREATE", g.user.id, division_id
    )
    if submit_now:
        PromoService.log_audit(
            "promo_entri", new_entri.id, "SUBMIT", g.user.id, division_id
        )
    db.session.commit()

    return jsonify(
        {
            "message": "Entri manual berhasil diajukan." if submit_now else "Entri manual berhasil disimpan sebagai draf.",
            "data": {"entri_id": str(new_entri.id), "promo_id": str(promo_id), "status": initial_status},
        }
    ), 201


@promo_bp.route("/entri/<uuid:entri_id>", methods=["PATCH"])
@require_auth
@require_permission("promo.create")
def update_entri(entri_id):
    entri = _get_entri(entri_id)
    if entri.created_by != g.user.id and not g.user.is_admin:
        raise Forbidden("Hanya pembuat entri atau admin yang dapat mengubah entri ini.")

    if entri.status not in ["DRAFT", "REJECTED"]:
        raise BadRequest(f"Entri berstatus {entri.status} tidak dapat diubah.")

    payload = request.get_json() or {}

    if "nominal" in payload:
        nom = payload["nominal"]
        if nom is not None and float(nom) > 0:
            entri.nominal = float(nom)
        else:
            raise UnprocessableEntity("Nominal harus lebih dari 0.")

    if "outlet_name" in payload:
        entri.outlet_name = payload["outlet_name"]
    if "no_dokumen" in payload:
        entri.no_dokumen = payload["no_dokumen"]
    if "tgl_dokumen" in payload:
        entri.tgl_dokumen = _to_date(payload["tgl_dokumen"]) if payload["tgl_dokumen"] else None
    if "periode_month" in payload:
        entri.periode_month = payload["periode_month"]
    if "is_ppn_included" in payload:
        entri.is_ppn_included = bool(payload["is_ppn_included"])
    if "kriteria" in payload:
        entri.kriteria = payload["kriteria"]

    if "pph_rate" in payload:
        entri.pph_rate = float(payload["pph_rate"]) if payload["pph_rate"] is not None else None
    if "pph_amount" in payload:
        entri.pph_amount = float(payload["pph_amount"]) if payload["pph_amount"] is not None else None
    # Auto-compute pph_amount from rate if rate changed but amount was not supplied
    if "pph_rate" in payload and "pph_amount" not in payload and payload.get("pph_rate") is not None:
        entri.pph_amount = _compute_pph(
            float(entri.nominal),
            bool(entri.is_ppn_included),
            11.0,
            float(payload["pph_rate"]),
        )

    submit_now = bool(payload.get("submit_now") or payload.get("status") == "SUBMITTED")
    validate_entri_budget(
        entri.promo_id,
        quantize_money(entri.nominal),
        exclude_entri_id=entri.id,
    )
    if submit_now:
        entri.status = "SUBMITTED"
        entri.submitted_at = datetime.now(timezone.utc)
        PromoService.log_audit("promo_entri", entri.id, "SUBMIT", g.user.id, entri.division_id)
    else:
        PromoService.log_audit("promo_entri", entri.id, "UPDATE", g.user.id, entri.division_id)

    sync_promo_visibility([entri.promo_id])
    entri.updated_at = datetime.now(timezone.utc)
    db.session.commit()

    return jsonify({
        "message": "Entri berhasil diajukan ulang." if submit_now else "Entri berhasil diperbarui.",
        "data": {"id": str(entri.id), "status": entri.status}
    }), 200


@promo_bp.route("/entri/<uuid:entri_id>/submit", methods=["POST"])
@require_auth
@require_permission("promo.create")
def submit_entri(entri_id):
    entri = _get_entri(entri_id)

    if entri.status not in ["DRAFT", "REJECTED"]:
        raise BadRequest(f"Entri tidak bisa disubmit dari status {entri.status}.")

    validate_entri_budget(
        entri.promo_id,
        quantize_money(entri.nominal),
        exclude_entri_id=entri.id,
    )

    entri.status = "SUBMITTED"
    entri.submitted_at = datetime.now(timezone.utc)
    entri.updated_at = datetime.now(timezone.utc)
    sync_promo_visibility([entri.promo_id])
    PromoService.log_audit(
        "promo_entri", entri.id, "SUBMIT", g.user.id, entri.division_id
    )

    db.session.commit()
    return jsonify({"message": "Entri berhasil disubmit ke validator."}), 200


@promo_bp.route("/entri/<uuid:entri_id>/approve", methods=["POST"])
@require_auth
@require_permission("promo.approve")
def approve_entri(entri_id):
    entri = _get_entri(entri_id)

    if entri.status != "SUBMITTED":
        raise BadRequest(
            f"Hanya entri SUBMITTED yang bisa disetujui (status: {entri.status})."
        )

    if entri.created_by == g.user.id and not g.user.is_admin:
        return jsonify(
            {
                "error": {
                    "code": "ENTRY_SELF_APPROVAL",
                    "message": "Maker-checker: tidak boleh menyetujui entri sendiri.",
                }
            }
        ), 403

    entri.status = "APPROVED"
    entri.approved_by = g.user.id
    entri.approved_at = datetime.now(timezone.utc)
    entri.updated_at = datetime.now(timezone.utc)

    promo_master = db.session.get(Promo, entri.promo_id)
    if promo_master and promo_master.status == "DRAFT":
        promo_master.status = "APPROVED"

    PromoService.log_audit(
        "promo_entri", entri.id, "APPROVE", g.user.id, entri.division_id
    )

    db.session.commit()
    return jsonify({"message": "Entri disetujui dan berstatus final."}), 200


@promo_bp.route("/entri/<uuid:entri_id>/reject", methods=["POST"])
@require_auth
@require_permission("promo.approve")
def reject_entri(entri_id):
    data = request.get_json() or {}
    reason = data.get("reason")
    if not reason:
        raise BadRequest("Alasan penolakan (reason) wajib diisi.")

    entri = _get_entri(entri_id)

    if entri.status != "SUBMITTED":
        raise BadRequest(
            f"Hanya entri SUBMITTED yang bisa ditolak (status: {entri.status})."
        )

    entri.status = "REJECTED"
    entri.reject_reason = reason
    entri.is_hidden = False
    entri.hidden_reason = None
    entri.updated_at = datetime.now(timezone.utc)
    sync_promo_visibility([entri.promo_id])
    PromoService.log_audit(
        "promo_entri",
        entri.id,
        "REJECT",
        g.user.id,
        entri.division_id,
        new_value=reason,
    )

    db.session.commit()
    return jsonify({"message": f"Entri ditolak. Alasan: {reason}"}), 200


@promo_bp.route("/entri", methods=["GET"])
@require_auth
@require_permission("promo.read")
def list_entri():
    division_id_str = request.args.get("division_id")
    status_filter = request.args.get("status")
    source_filter = request.args.get("source")
    keyword = (request.args.get("q") or "").strip()
    page = max(int(request.args.get("page", 1)), 1)
    size = min(max(int(request.args.get("size", 25)), 1), 100)

    user_divisions = [m.division_id for m in g.user.division_memberships]
    division_filter = uuid.UUID(division_id_str) if division_id_str else None

    def scope(query):
        if g.user.is_admin:
            if division_filter:
                return query.filter(PromoEntri.division_id == division_filter)
            return query

        if division_filter:
            if division_filter not in user_divisions:
                raise Forbidden("Anda tidak punya akses ke divisi ini.")
            q = query.filter(PromoEntri.division_id == division_filter)
        else:
            active_div = g.user.last_division_id or (user_divisions[0] if user_divisions else None)
            if active_div and active_div in user_divisions:
                q = query.filter(PromoEntri.division_id == active_div)
            else:
                q = query.filter(PromoEntri.division_id.in_(user_divisions))

        # Maker-checker privacy: Non-admin only sees their own DRAFT entries;
        # submitted, approved, and rejected entries remain visible to the entire division
        return q.filter(
            or_(
                PromoEntri.status != "DRAFT",
                PromoEntri.created_by == g.user.id
            )
        )

    def with_keyword(query):
        if not keyword:
            return query
        like = f"%{keyword}%"
        return query.filter(
            Promo.kode_promo.ilike(like)
            | Promo.nama_promo.ilike(like)
            | PromoEntri.outlet_name.ilike(like)
            | PromoEntri.no_dokumen.ilike(like)
        )

    base = db.session.query(PromoEntri, Promo).join(
        Promo, PromoEntri.promo_id == Promo.id
    )
    base = with_keyword(scope(base))
    if status_filter == "HIDDEN":
        base = base.filter(PromoEntri.is_hidden.is_(True))
    elif status_filter:
        base = base.filter(PromoEntri.status == status_filter)
        if not keyword:
            base = base.filter(PromoEntri.is_hidden.is_(False))
    elif not keyword:
        base = base.filter(PromoEntri.is_hidden.is_(False))

    if source_filter:
        base = base.filter(PromoEntri.source == source_filter)

    total = base.count()
    rows = (
        base.order_by(PromoEntri.created_at.desc())
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )

    count_query = with_keyword(
        scope(
            db.session.query(PromoEntri.status, func.count(PromoEntri.id)).join(
                Promo, PromoEntri.promo_id == Promo.id
            )
        )
    )
    if not keyword:
        count_query = count_query.filter(PromoEntri.is_hidden.is_(False))
    counts = {status: count for status, count in count_query.group_by(PromoEntri.status).all()}
    hidden_count = (
        with_keyword(
            scope(
                db.session.query(func.count(PromoEntri.id)).join(
                    Promo, PromoEntri.promo_id == Promo.id
                )
            )
        )
        .filter(PromoEntri.is_hidden.is_(True))
        .scalar()
        or 0
    )
    counts["HIDDEN"] = hidden_count

    division_labels = {d.id: d.label for d in db.session.query(Division).all()}
    user_labels = {
        u.id: (u.full_name or u.username)
        for u in db.session.query(AppUser).all()
    }

    entri_ids = [entri.id for entri, _ in rows]
    rolled_ids = set()
    if entri_ids:
        rolled_ids = {
            r[0]
            for r in db.session.query(RealisasiBaris.promo_entri_id)
            .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
            .filter(
                RealisasiBaris.promo_entri_id.in_(entri_ids),
                Realisasi.status.in_(ACTIVE_STATUSES),
            )
            .all()
        }

    data = []
    for entri, master in rows:
        if master.periode_month:
            periode = master.periode_month
        elif master.periode_start and master.periode_end:
            periode = f"{master.periode_start} s/d {master.periode_end}"
        else:
            periode = None

        data.append(
            {
                "id": str(entri.id),
                "promo_id": str(master.id),
                "kode_promo": master.kode_promo,
                "nama_promo": master.nama_promo,
                "jenis_promo": master.jenis_promo,
                "periode": periode,
                "divisi": division_labels.get(entri.division_id),
                "outlet_name": entri.outlet_name,
                "no_dokumen": entri.no_dokumen,
                "tgl_dokumen": (
                    entri.tgl_dokumen.isoformat() if entri.tgl_dokumen else None
                ),
                "nominal": float(entri.nominal),
                "pph_rate": float(entri.pph_rate) if entri.pph_rate is not None else None,
                "pph_amount": float(entri.pph_amount) if entri.pph_amount is not None else None,
                "status": entri.status,
                "is_realized": entri.id in rolled_ids,
                "is_hidden": bool(entri.is_hidden),
                "hidden_reason": entri.hidden_reason,
                "visibility_status": visibility_status_for(entri.status, bool(entri.is_hidden)),
                "source": entri.source,
                "created_at": entri.created_at.isoformat(),
                "created_by": user_labels.get(entri.created_by),
                "reject_reason": entri.reject_reason,
            }
        )

    return jsonify(
        {
            "data": data,
            "meta": {
                "page": page,
                "size": size,
                "total": total,
                "counts": counts,
            },
        }
    ), 200


@promo_bp.route("/entri/<uuid:entri_id>", methods=["GET"])
@require_auth
@require_permission("promo.read")
def get_entri_detail(entri_id):
    entri = _get_entri(entri_id)
    master = db.session.get(Promo, entri.promo_id)

    if master.periode_month:
        periode = master.periode_month
    elif master.periode_start and master.periode_end:
        periode = f"{master.periode_start} s/d {master.periode_end}"
    else:
        periode = None

    document = None
    if entri.document_id:
        doc = db.session.get(Document, entri.document_id)
        if doc is not None:
            document = {
                "id": str(doc.id),
                "original_name": doc.original_name,
                "mime_detected": doc.mime_detected,
                "size_bytes": doc.size_bytes,
                "page_count": doc.page_count,
            }

    actor_labels = {
        u.id: (u.full_name or u.username) for u in db.session.query(AppUser).all()
    }

    audits = (
        db.session.query(PromoAudit)
        .filter(PromoAudit.entity == "promo_entri", PromoAudit.entity_id == entri.id)
        .order_by(PromoAudit.ts.asc())
        .all()
    )
    audit_trail = [
        {
            "ts": row.ts.isoformat(),
            "action": row.action,
            "field": row.field,
            "old_value": row.old_value,
            "new_value": row.new_value,
            "actor": actor_labels.get(row.actor_id),
        }
        for row in audits
    ]

    return jsonify(
        {
            "data": {
                "id": str(entri.id),
                "kode_promo": master.kode_promo,
                "nama_promo": master.nama_promo,
                "jenis_promo": master.jenis_promo,
                "periode": periode,
                "outlet_name": entri.outlet_name,
                "no_dokumen": entri.no_dokumen,
                "tgl_dokumen": entri.tgl_dokumen.isoformat() if entri.tgl_dokumen else None,
                "nominal": float(entri.nominal),
                "pph_rate": float(entri.pph_rate) if entri.pph_rate is not None else None,
                "pph_amount": float(entri.pph_amount) if entri.pph_amount is not None else None,
                "is_ppn_included": entri.is_ppn_included,
                "kriteria": entri.kriteria,
                "status": entri.status,
                "source": entri.source,
                "confidence_min": (
                    float(entri.confidence_min) if entri.confidence_min is not None else None
                ),
                "provenance": entri.provenance or {},
                "created_at": entri.created_at.isoformat(),
                "created_by": actor_labels.get(entri.created_by),
                "created_by_id": str(entri.created_by) if entri.created_by else None,
                "submitted_at": (
                    entri.submitted_at.isoformat() if entri.submitted_at else None
                ),
                "approved_at": entri.approved_at.isoformat() if entri.approved_at else None,
                "approved_by": actor_labels.get(entri.approved_by),
                "reject_reason": entri.reject_reason,
                "document": document,
                "audit_trail": audit_trail,
            }
        }
    ), 200


@promo_bp.route("/documents/<uuid:document_id>/preview", methods=["GET"])
@require_auth
@require_permission("promo.read")
def document_preview(document_id):
    document = db.session.get(Document, document_id)
    if not document:
        raise NotFound("Dokumen tidak ditemukan.")
    if not g.user.is_admin and document.division_id != g.user.last_division_id:
        raise Forbidden("Dokumen ini milik divisi lain.")

    try:
        image = render_preview_png(document.storage_path, document.mime_detected)
    except Exception:
        # A missing file and a corrupt render both land here; log which one so the
        # 404 is not the only evidence.
        logger.warning(
            "document preview failed for %s (%s)", document.id, document.storage_path, exc_info=True
        )
        raise NotFound("Pratinjau dokumen tidak tersedia.")

    return send_file(io.BytesIO(image), mimetype="image/png", max_age=3600)


@promo_bp.route("/export.xlsx", methods=["GET"])
@require_auth
@require_permission("promo.export")
def export_promo_excel():

    division_id_str = request.args.get("division_id")
    status_filter = request.args.get("status")

    query = db.session.query(PromoEntri, Promo).join(
        Promo, PromoEntri.promo_id == Promo.id
    )

    user_divisions = [m.division_id for m in g.user.division_memberships]
    division_filter = uuid.UUID(division_id_str) if division_id_str else None

    if g.user.is_admin:
        if division_filter:
            query = query.filter(PromoEntri.division_id == division_filter)
    elif division_filter:
        if division_filter not in user_divisions:
            raise Forbidden("Anda tidak punya akses ke divisi ini.")
        query = query.filter(PromoEntri.division_id == division_filter)
    else:
        active_div = g.user.last_division_id or (user_divisions[0] if user_divisions else None)
        if active_div and active_div in user_divisions:
            query = query.filter(PromoEntri.division_id == active_div)
        else:
            query = query.filter(PromoEntri.division_id.in_(user_divisions))

    if status_filter == "HIDDEN":
        query = query.filter(PromoEntri.is_hidden.is_(True))
    elif status_filter:
        query = query.filter(PromoEntri.status == status_filter)

    results = query.order_by(PromoEntri.created_at.desc()).all()

    division_labels = {d.id: d.label for d in db.session.query(Division).all()}

    wb = Workbook()
    ws = wb.active
    ws.title = "Data Promo"

    headers = [
        "Tanggal Input",
        "Divisi",
        "Jenis Promo",
        "Kode Promo",
        "Nama Promo",
        "Periode",
        "Nama Outlet",
        "No Kwitansi/Dokumen",
        "Tanggal Kwitansi",
        "Kriteria",
        "Nominal (Gross)",
        "PPN Terhitung",
        "PPH Rate (%)",
        "PPH Amount",
        "Nominal (DPP)",
        "Status",
        "Sumber Entri",
    ]

    ws.append(headers)

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(
        start_color="4F81BD", end_color="4F81BD", fill_type="solid"
    )
    for col_num, cell in enumerate(ws[1], 1):
        cell.font = header_font
        cell.fill = header_fill
        ws.column_dimensions[cell.column_letter].width = 18

    for entri, master in results:
        gross = float(entri.nominal)
        ppn_rate = float(master.ppn_rate or 11)
        dpp = float(calculate_dpp(gross, bool(entri.is_ppn_included), ppn_rate))
        ppn = (
            round(gross - dpp, 2)
            if entri.is_ppn_included
            else round(gross * ppn_rate / 100, 2)
        )

        if master.periode_month:
            periode = master.periode_month
        elif master.periode_start and master.periode_end:
            periode = f"{master.periode_start} s/d {master.periode_end}"
        else:
            periode = "-"

        row = [
            entri.created_at.strftime("%Y-%m-%d %H:%M") if entri.created_at else "",
            division_labels.get(entri.division_id, str(entri.division_id)[:8]),
            master.jenis_promo,
            master.kode_promo,
            master.nama_promo,
            periode,
            entri.outlet_name or "-",
            entri.no_dokumen or "-",
            entri.tgl_dokumen.strftime("%Y-%m-%d") if entri.tgl_dokumen else "-",
            entri.kriteria or "-",
            gross,
            ppn,
            float(entri.pph_rate) if entri.pph_rate is not None else "",
            float(entri.pph_amount) if entri.pph_amount is not None else "",
            dpp,
            entri.status,
            entri.source,
        ]
        ws.append(row)

    for row in ws.iter_rows(min_row=2, min_col=11, max_col=15):
        for cell in row:
            cell.number_format = "#,##0.00"

    ws.freeze_panes = "A2"

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)

    filename = f"Export_Promo_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"

    return send_file(
        out,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=filename,
    )
